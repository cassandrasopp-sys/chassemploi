"""Export des CV et lettres en PDF (ReportLab) et DOCX (python-docx).

Fonctionnement en deux temps :

1. `build_layout` transforme le contenu structuré du CV en une suite de blocs neutres
   (en-tête, rubrique, entrée datée, paragraphe, lignes « libellé : valeur »…), en appliquant
   les usages du pays (`cv_conventions`) : langue des rubriques, ordre, informations
   personnelles, niveaux de langue ;
2. un moteur de rendu dessine ces blocs en PDF ou en DOCX avec le style du modèle choisi.

Le contenu n'est jamais modifié ici : l'export ne fait que présenter.

Modèles, tous en colonne unique avec des intitulés de rubriques standards (structure la mieux
lue par les logiciels de tri) :

- « latex » (par défaut) reproduit un CV composé avec LaTeX : police Computer Modern (CMU Serif,
  licence SIL OFL, fichiers dans `app/assets/fonts`), en-tête centré, rubriques en capitales,
  intitulé en gras et dates alignées à droite, rubrique unique « Expérience et projets » ;
- « moderne » : sans empattements, accent violet, filet sous les rubriques ;
- « compact » : variante resserrée pour tenir sur une page.

Mise en forme dans le texte : `**mot**` est rendu en gras (comme `\\textbf{}` en LaTeX), dans les
puces comme dans le résumé.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.shared import Cm as DocxCm
from docx.shared import Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.services import cv_conventions as conv

FONTS_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"

# ----------------------------------------------------------------------------- modèles


@dataclass(frozen=True)
class Template:
    key: str
    label: str
    description: str
    accent: str  # couleur des titres (hexadécimal, sans #)
    docx_font: str
    pdf_font: str
    pdf_bold: str
    pdf_mono: str
    base_size: float
    margin_cm: float
    centered_header: bool
    uppercase_name: bool
    section_rule: bool
    #: Expériences et projets réunis dans une seule rubrique, triés du plus récent au plus ancien.
    merge_experience_projects: bool
    bullet_spacing: float = 2.0


TEMPLATES: dict[str, Template] = {
    "latex": Template("latex", "LaTeX classique", "Police Computer Modern, en-tête centré, rubriques en capitales : "
                      "le rendu d'un CV composé avec LaTeX.", "000000", "CMU Serif", "CMU", "CMU-Bold", "CMU-Mono",
                      10.0, 1.75, True, True, False, True, bullet_spacing=2.0),
    "moderne": Template("moderne", "Moderne", "Sans empattements, accent violet, filet sous les rubriques.", "6D31A2",
                        "Calibri", "Helvetica", "Helvetica-Bold", "Courier", 10.5, 1.8, False, False, True, False),
    "compact": Template("compact", "Compact", "Resserré, pensé pour tenir sur une page.", "4C1D95",
                        "Arial", "Helvetica", "Helvetica-Bold", "Courier", 9.5, 1.4, False, False, True, False,
                        bullet_spacing=1.0),
}  # fmt: skip
#: Anciennes clés de modèle conservées pour les versions déjà enregistrées.
ALIASES = {"classique": "latex"}
DEFAULT_TEMPLATE = "latex"


def get_template(key: str | None) -> Template:
    key = ALIASES.get(key or "", key or "")
    return TEMPLATES.get(key, TEMPLATES[DEFAULT_TEMPLATE])


_fonts_registered = False


def _register_fonts() -> None:
    """Enregistre la police Computer Modern auprès de ReportLab (une seule fois par processus)."""
    global _fonts_registered
    if _fonts_registered:
        return
    for name, file in (("CMU", "cmu-serif-500-roman.ttf"), ("CMU-Bold", "cmu-serif-700-roman.ttf"),
                       ("CMU-Italic", "cmu-serif-500-italic.ttf"), ("CMU-BoldItalic", "cmu-serif-700-italic.ttf"),
                       ("CMU-Mono", "cmu-typewriter-text-500-roman.ttf")):  # fmt: skip
        pdfmetrics.registerFont(TTFont(name, str(FONTS_DIR / file)))
    pdfmetrics.registerFontFamily(
        "CMU", normal="CMU", bold="CMU-Bold", italic="CMU-Italic", boldItalic="CMU-BoldItalic"
    )
    _fonts_registered = True


# ----------------------------------------------------------------------------- mise en page neutre


@dataclass
class Header:
    name: str
    headline: str
    contact: str
    link: str  # profil LinkedIn ou site, affiché à part en police à chasse fixe
    personal: list[str]


@dataclass
class Section:
    title: str


@dataclass
class Entry:
    title: str
    date: str
    subtitle: str
    bullets: list[str] = field(default_factory=list)


@dataclass
class Text:
    text: str


@dataclass
class Labeled:
    """Lignes « libellé : valeur » (compétences par catégorie, langues)."""

    rows: list[tuple[str, str]]


Block = Header | Section | Entry | Text | Labeled

_PRESENT = re.compile(r"pr[ée]sent|aujourd|en cours|actuel|now|current|today", re.IGNORECASE)


def _date_key(value: str, *, missing_is_present: bool) -> tuple[int, int]:
    """Clé de tri (année, mois) d'une date libre : « 06/2025 », « 2024 », « Présent »…"""
    text = (value or "").strip()
    if not text:
        return (9999, 12) if missing_is_present else (0, 0)
    if _PRESENT.search(text):
        return (9999, 12)
    if match := re.search(r"(?:(\d{1,2})[/.\-])?((?:19|20)\d{2})", text):
        return (int(match.group(2)), int(match.group(1) or 0))
    return (0, 0)


def _period(item: dict[str, Any], present: str) -> str:
    start, end = (item.get("start") or "").strip(), (item.get("end") or "").strip()
    if _PRESENT.search(end):
        end = present
    if start and end:
        return start if start == end else f"{start} – {end}"
    if start and not end and item.get("_kind") in ("experience", "project"):
        return f"{start} – {present}"
    return start or end


def _bullets(item: dict[str, Any]) -> list[str]:
    bullets = item.get("bullets")
    if isinstance(bullets, list):
        return [str(b).strip() for b in bullets if str(b).strip()]
    return [
        line.strip("•- ").strip() for line in str(item.get("description") or "").splitlines() if line.strip()
    ]


def _experience_entries(
    content: dict[str, Any], labels: dict[str, str], merge: bool
) -> list[tuple[str, list[Entry]]]:
    experiences = [{**e, "_kind": "experience"} for e in content.get("experiences") or []]
    projects = [{**p, "_kind": "project"} for p in content.get("projects") or []]

    def entry(item: dict[str, Any]) -> Entry:
        organisation = item.get("company") if item["_kind"] == "experience" else item.get("organization")
        subtitle = ", ".join(v for v in (organisation, item.get("location")) if v)
        return Entry(item.get("title") or "", _period(item, labels["present"]), subtitle, _bullets(item))

    if merge:
        # Tri du plus récent au plus ancien : d'abord la date de fin (« Présent » en tête), puis le début.
        # Tri stable : à dates égales, l'ordre saisi dans le profil est conservé.
        merged = sorted(
            experiences + projects,
            key=lambda i: (
                _date_key(i.get("end", ""), missing_is_present=True),
                _date_key(i.get("start", ""), missing_is_present=False),
            ),
            reverse=True,
        )
        return [(labels["experience_projects"], [entry(i) for i in merged])] if merged else []
    sections = []
    if experiences:
        sections.append((labels["experiences"], [entry(i) for i in experiences]))
    if projects:
        sections.append((labels["projects"], [entry(i) for i in projects]))
    return sections


def build_layout(content: dict[str, Any], template: Template, country: str | None) -> list[Block]:
    """Blocs du CV, dans l'ordre d'affichage, selon le modèle et les usages du pays."""
    convention = conv.convention_for(country)
    labels = conv.titles(convention)
    blocks: list[Block] = []
    name = content.get("full_name") or ""
    blocks.append(
        Header(
            name=name.upper() if template.uppercase_name else name,
            headline=content.get("headline") or "",
            contact=" | ".join(
                v for v in (content.get("location"), content.get("phone"), content.get("email")) if v
            ),
            link=content.get("linkedin") or "",
            personal=conv.personal_lines(content.get("personal") or {}, convention),
        )
    )

    def languages() -> None:
        rows = [
            (lang.get("name", ""), conv.language_level(lang.get("level", ""), convention))
            for lang in content.get("languages") or []
            if lang.get("name")
        ]
        if rows:
            blocks.extend([Section(labels["languages"]), Labeled(rows)])

    if content.get("summary"):
        blocks.extend([Section(labels["summary"]), Text(content["summary"])])
    if convention.languages_first:
        languages()
    if content.get("education"):
        blocks.append(Section(labels["education"]))
        for edu in content["education"]:
            blocks.append(Entry(edu.get("degree") or "", _period(edu, labels["present"]), edu.get("school") or "",
                                [edu["details"]] if edu.get("details") else []))  # fmt: skip
    for title, entries in _experience_entries(content, labels, template.merge_experience_projects):
        blocks.append(Section(title))
        blocks.extend(entries)

    groups = [g for g in content.get("skill_groups") or [] if g.get("label") and g.get("items")]
    if groups:
        # Avec des catégories, seules elles sont affichées : la liste à plat sert au score et ferait doublon.
        blocks.extend(
            [Section(labels["skills"]), Labeled([(g["label"], ", ".join(g["items"])) for g in groups])]
        )
    elif content.get("skills"):
        blocks.extend([Section(labels["skills"]), Text(", ".join(content["skills"]))])
    if content.get("certifications"):
        blocks.extend([Section(labels["certifications"]), Text(", ".join(content["certifications"]))])
    if content.get("qualities"):
        blocks.extend([Section(labels["qualities"]), Text(" | ".join(content["qualities"]))])
    if not convention.languages_first:
        languages()
    if content.get("interests"):
        blocks.extend([Section(labels["interests"]), Text(", ".join(content["interests"]))])
    return blocks


_BOLD = re.compile(r"\*\*(.+?)\*\*")


def _rich(text: str) -> str:
    """Texte échappé pour ReportLab, avec `**gras**` converti en balises."""
    return _BOLD.sub(r"<b>\1</b>", escape(text or "")).replace("\n", "<br/>")


def _runs(text: str) -> list[tuple[str, bool]]:
    """Découpe `**gras**` en segments (texte, gras) pour Word."""
    parts, last = [], 0
    for match in _BOLD.finditer(text or ""):
        if match.start() > last:
            parts.append((text[last : match.start()], False))
        parts.append((match.group(1), True))
        last = match.end()
    if last < len(text or ""):
        parts.append((text[last:], False))
    return parts


# ----------------------------------------------------------------------------- PDF


def cv_pdf(content: dict[str, Any], template_key: str | None, country: str | None = None) -> bytes:
    template = get_template(template_key)
    if template.pdf_font == "CMU":
        _register_fonts()
    size, accent = template.base_size, colors.HexColor(f"#{template.accent}")
    align = TA_CENTER if template.centered_header else TA_LEFT
    base = ParagraphStyle("base", fontName=template.pdf_font, fontSize=size, leading=size * 1.25)
    if template.pdf_font == "CMU":
        base.fontName = "CMU"  # famille enregistrée : <b> utilise CMU-Bold
    s = {
        "name": ParagraphStyle("name", parent=base, fontName=template.pdf_bold if not template.uppercase_name else template.pdf_font,
                               fontSize=size + 6.5, leading=size + 8, textColor=accent, alignment=align),
        "headline": ParagraphStyle("headline", parent=base, alignment=align, leading=size * 1.2),
        "contact": ParagraphStyle("contact", parent=base, alignment=align, leading=size * 1.2),
        "link": ParagraphStyle("link", parent=base, alignment=align, leading=size * 1.2),
        "section": ParagraphStyle("section", parent=base, fontName=template.pdf_bold, fontSize=size + 2.5, leading=size + 4,
                                  textColor=accent, spaceBefore=size * 0.75, spaceAfter=1),
        "entry_title": ParagraphStyle("entry_title", parent=base, fontName=template.pdf_bold),
        "entry_date": ParagraphStyle("entry_date", parent=base, alignment=2),
        "bullet": ParagraphStyle("bullet", parent=base, leftIndent=10, bulletIndent=0, spaceBefore=template.bullet_spacing),
    }  # fmt: skip
    # Largeur utile du cadre ReportLab : marges moins ses 6 pt de retrait de chaque côté.
    width = A4[0] - 2 * template.margin_cm * cm - 12
    story: list[Any] = []
    for block in build_layout(content, template, country):
        if isinstance(block, Header):
            story.append(Paragraph(_rich(block.name), s["name"]))
            if block.headline:
                story.append(Paragraph(_rich(block.headline), s["headline"]))
            if block.contact:
                story.append(Paragraph(_rich(block.contact), s["contact"]))
            if block.link:
                story.append(
                    Paragraph(
                        f'LinkedIn : <font name="{template.pdf_mono}">{escape(block.link)}</font>', s["link"]
                    )
                )
            for line in block.personal:
                story.append(Paragraph(_rich(line), s["contact"]))
        elif isinstance(block, Section):
            story.append(Paragraph(escape(block.title.upper()), s["section"]))
            if template.section_rule:
                story.append(
                    HRFlowable(width="100%", thickness=0.6, color=accent, spaceBefore=1, spaceAfter=3)
                )
        elif isinstance(block, Entry):
            row = Table([[Paragraph(_rich(block.title), s["entry_title"]), Paragraph(escape(block.date), s["entry_date"])]],
                        colWidths=[width * 0.74, width * 0.26])  # fmt: skip
            row.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                     ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                                     ("VALIGN", (0, 0), (-1, -1), "TOP")]))  # fmt: skip
            parts: list[Any] = [Spacer(1, 2), row]
            if block.subtitle:
                parts.append(Paragraph(_rich(block.subtitle), base))
            # Le titre ne reste jamais seul en bas de page : il part avec sa première puce.
            first = [Paragraph(_rich(block.bullets[0]), s["bullet"], bulletText="•")] if block.bullets else []
            story.append(KeepTogether(parts + first))
            story += [Paragraph(_rich(b), s["bullet"], bulletText="•") for b in block.bullets[1:]]
        elif isinstance(block, Text):
            story.append(Paragraph(_rich(block.text), base))
        elif isinstance(block, Labeled):
            story += [
                Paragraph(f"<b>{escape(label)} :</b> {_rich(value)}", base) for label, value in block.rows
            ]

    buffer = io.BytesIO()
    margin = template.margin_cm * cm
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=margin + 0.2 * cm,
                      bottomMargin=margin, title=f"CV — {content.get('full_name', '')}",
                      author=content.get("full_name", "")).build(story)  # fmt: skip
    return buffer.getvalue()


# ----------------------------------------------------------------------------- DOCX


def cv_docx(content: dict[str, Any], template_key: str | None, country: str | None = None) -> bytes:
    """Version Word. Le modèle LaTeX utilise la police « CMU Serif » : Word l'affiche si elle est
    installée sur l'ordinateur (fichiers fournis dans app/assets/fonts), sinon il la remplace."""
    template = get_template(template_key)
    accent = RGBColor.from_string(template.accent)
    size = template.base_size
    doc = Document()
    section = doc.sections[0]
    section.left_margin = section.right_margin = section.bottom_margin = DocxCm(template.margin_cm)
    section.top_margin = DocxCm(template.margin_cm + 0.4)
    section.page_width, section.page_height = DocxCm(21), DocxCm(29.7)  # A4 (Word part en Letter)
    text_width = DocxCm(21 - 2 * template.margin_cm)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = template.docx_font, Pt(size)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.05
    center = WD_ALIGN_PARAGRAPH.CENTER if template.centered_header else WD_ALIGN_PARAGRAPH.LEFT

    def paragraph(text: str = "", *, bold=False, size_pt: float | None = None, color: RGBColor | None = None,
                  alignment=None, before: float = 0, mono: bool = False):  # fmt: skip
        p = doc.add_paragraph()
        for chunk, strong in _runs(text):
            run = p.add_run(chunk)
            run.bold = bold or strong
            if size_pt:
                run.font.size = Pt(size_pt)
            if color is not None:
                run.font.color.rgb = color
            if mono:
                run.font.name = "Consolas"
        if alignment is not None:
            p.alignment = alignment
        p.paragraph_format.space_before = Pt(before)
        return p

    for block in build_layout(content, template, country):
        if isinstance(block, Header):
            paragraph(
                block.name, bold=not template.uppercase_name, size_pt=size + 7, color=accent, alignment=center
            )
            for line in (block.headline, block.contact):
                if line:
                    paragraph(line, alignment=center)
            if block.link:
                p = paragraph("LinkedIn : ", alignment=center)
                p.add_run(block.link).font.name = "Consolas"
            for line in block.personal:
                paragraph(line, alignment=center)
        elif isinstance(block, Section):
            p = paragraph(block.title.upper(), bold=True, size_pt=size + 2.5, color=accent, before=size * 0.9)
            if template.section_rule:
                p.paragraph_format.space_after = Pt(2)
        elif isinstance(block, Entry):
            p = paragraph(before=2)
            p.paragraph_format.tab_stops.add_tab_stop(text_width, WD_TAB_ALIGNMENT.RIGHT)
            p.paragraph_format.keep_with_next = True
            for chunk, _ in _runs(block.title) or [("", False)]:
                p.add_run(chunk).bold = True
            p.add_run(f"\t{block.date}")
            if block.subtitle:
                paragraph(block.subtitle).paragraph_format.keep_with_next = bool(block.bullets)
            for bullet in block.bullets:
                b = doc.add_paragraph(style="List Bullet")
                for chunk, strong in _runs(bullet):
                    b.add_run(chunk).bold = strong
                b.paragraph_format.space_before = Pt(template.bullet_spacing)
        elif isinstance(block, Text):
            paragraph(block.text)
        elif isinstance(block, Labeled):
            for label, value in block.rows:
                p = doc.add_paragraph()
                p.add_run(f"{label} : ").bold = True
                for chunk, strong in _runs(value):
                    p.add_run(chunk).bold = strong
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


# ----------------------------------------------------------------------------- lettres


def letter_docx(text: str, sender: dict[str, str]) -> bytes:
    doc = Document()
    for section in doc.sections:
        section.left_margin = section.right_margin = DocxCm(2.5)
    doc.styles["Normal"].font.name, doc.styles["Normal"].font.size = "Calibri", Pt(11)
    for line in (sender.get("name"), sender.get("email"), sender.get("phone"), sender.get("location")):
        if line:
            doc.add_paragraph(line).paragraph_format.space_after = Pt(0)
    doc.add_paragraph()
    for block in text.split("\n\n"):
        if block.strip():
            doc.add_paragraph(block.strip()).paragraph_format.space_after = Pt(10)
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def letter_pdf(text: str, sender: dict[str, str]) -> bytes:
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=11, leading=16, spaceAfter=10)
    head = ParagraphStyle("head", parent=base, spaceAfter=0, leading=14)
    story: list[Any] = [
        Paragraph(escape(line), head)
        for line in (sender.get("name"), sender.get("email"), sender.get("phone"), sender.get("location"))
        if line
    ]
    story.append(Spacer(1, 22))
    story += [
        Paragraph(escape(block.strip()).replace("\n", "<br/>"), base)
        for block in text.split("\n\n")
        if block.strip()
    ]
    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2.5 * cm, rightMargin=2.5 * cm, topMargin=2.5 * cm, bottomMargin=2.5 * cm,
                      title="Lettre de motivation", author=sender.get("name", "")).build(story)  # fmt: skip
    return buffer.getvalue()

"""Export des CV et lettres en DOCX (python-docx) et PDF (ReportLab).

Trois modèles, tous en colonne unique avec des intitulés standards : c'est la
structure la mieux lue par les ATS. Le rendu varie par la typographie et l'accent.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from typing import Any
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm as DocxCm
from docx.shared import Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer


@dataclass(frozen=True)
class Template:
    key: str
    label: str
    description: str
    accent: str  # couleur hexadécimale des titres
    font: str  # police DOCX
    pdf_font: str
    pdf_bold: str
    base_size: float
    centered_header: bool
    margin_cm: float


TEMPLATES: dict[str, Template] = {
    "moderne": Template("moderne", "Moderne", "Accent violet, titres nets, lecture aérée.", "6D31A2",
                        "Calibri", "Helvetica", "Helvetica-Bold", 10.5, False, 1.8),
    "classique": Template("classique", "Classique", "Sobre et institutionnel, en-tête centré, police à empattements.",
                          "1F2937", "Georgia", "Times-Roman", "Times-Bold", 11, True, 2.0),
    "compact": Template("compact", "Compact", "Dense, pensé pour tenir sur une page.", "4C1D95",
                        "Arial", "Helvetica", "Helvetica-Bold", 9.5, False, 1.4),
}  # fmt: skip

SECTION_TITLES = {
    "summary": "Profil",
    "experiences": "Expérience professionnelle",
    "education": "Formation",
    "skills": "Compétences",
    "languages": "Langues",
    "certifications": "Certifications",
    "interests": "Centres d'intérêt",
}


def get_template(key: str) -> Template:
    return TEMPLATES.get(key, TEMPLATES["moderne"])


def _contact_line(content: dict[str, Any]) -> str:
    return "  |  ".join(
        v
        for v in (
            content.get("email"),
            content.get("phone"),
            content.get("location"),
            content.get("linkedin"),
        )
        if v
    )


def _period(item: dict[str, Any]) -> str:
    return " – ".join(v for v in (item.get("start"), item.get("end")) if v)


# ---------------------------------------------------------------- DOCX --


def cv_docx(content: dict[str, Any], template_key: str) -> bytes:
    tpl = get_template(template_key)
    accent = RGBColor.from_string(tpl.accent)
    doc = Document()
    for section in doc.sections:
        section.left_margin = section.right_margin = DocxCm(tpl.margin_cm)
        section.top_margin = section.bottom_margin = DocxCm(tpl.margin_cm)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = tpl.font, Pt(tpl.base_size)
    normal.paragraph_format.space_after = Pt(2)
    align = WD_ALIGN_PARAGRAPH.CENTER if tpl.centered_header else WD_ALIGN_PARAGRAPH.LEFT

    def paragraph(
        text: str,
        *,
        size: float | None = None,
        bold=False,
        color: RGBColor | None = None,
        italic=False,
        alignment=None,
        after=2.0,
    ):
        p = doc.add_paragraph()
        run = p.add_run(text)
        run.bold, run.italic = bold, italic
        if size:
            run.font.size = Pt(size)
        if color is not None:
            run.font.color.rgb = color
        if alignment is not None:
            p.alignment = alignment
        p.paragraph_format.space_after = Pt(after)
        return p

    def heading(key: str) -> None:
        p = paragraph(SECTION_TITLES[key].upper(), size=tpl.base_size + 1, bold=True, color=accent, after=3)
        p.paragraph_format.space_before = Pt(9)

    paragraph(
        content.get("full_name") or "",
        size=tpl.base_size + 11,
        bold=True,
        color=accent,
        alignment=align,
        after=0,
    )
    if content.get("headline"):
        paragraph(content["headline"], size=tpl.base_size + 1.5, alignment=align, after=1)
    if contact := _contact_line(content):
        paragraph(contact, size=tpl.base_size - 1, alignment=align, after=4)
    if content.get("summary"):
        heading("summary")
        paragraph(content["summary"])
    if content.get("experiences"):
        heading("experiences")
        for exp in content["experiences"]:
            title = " — ".join(v for v in (exp.get("title"), exp.get("company")) if v)
            paragraph(title, bold=True, after=0)
            if meta := "  |  ".join(v for v in (_period(exp), exp.get("location")) if v):
                paragraph(meta, italic=True, size=tpl.base_size - 1, after=1)
            for bullet in exp.get("bullets") or []:
                doc.add_paragraph(bullet, style="List Bullet").paragraph_format.space_after = Pt(1)
    if content.get("education"):
        heading("education")
        for edu in content["education"]:
            paragraph(" — ".join(v for v in (edu.get("degree"), edu.get("school")) if v), bold=True, after=0)
            if period := _period(edu):
                paragraph(period, italic=True, size=tpl.base_size - 1, after=1)
            if edu.get("details"):
                paragraph(edu["details"])
    if content.get("skills"):
        heading("skills")
        paragraph(", ".join(content["skills"]))
    if content.get("languages"):
        heading("languages")
        paragraph(
            ", ".join(
                f"{lang.get('name')} ({lang.get('level')})" if lang.get("level") else lang.get("name", "")
                for lang in content["languages"]
            )
        )
    for key in ("certifications", "interests"):
        if content.get(key):
            heading(key)
            paragraph(", ".join(content[key]))
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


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


# ----------------------------------------------------------------- PDF --


def _safe(text: str) -> str:
    return escape(text or "").replace("\n", "<br/>")


def cv_pdf(content: dict[str, Any], template_key: str) -> bytes:
    tpl = get_template(template_key)
    accent = colors.HexColor(f"#{tpl.accent}")
    size = tpl.base_size
    align = TA_CENTER if tpl.centered_header else TA_LEFT
    base = ParagraphStyle("base", fontName=tpl.pdf_font, fontSize=size, leading=size * 1.38, spaceAfter=2)
    styles = {
        "name": ParagraphStyle(
            "name",
            parent=base,
            fontName=tpl.pdf_bold,
            fontSize=size + 11,
            leading=size + 14,
            textColor=accent,
            alignment=align,
        ),
        "headline": ParagraphStyle(
            "headline", parent=base, fontSize=size + 1.5, leading=size + 5, alignment=align
        ),
        "contact": ParagraphStyle(
            "contact",
            parent=base,
            fontSize=size - 1,
            textColor=colors.HexColor("#4B5563"),
            alignment=align,
            spaceAfter=4,
        ),
        "section": ParagraphStyle(
            "section",
            parent=base,
            fontName=tpl.pdf_bold,
            fontSize=size + 1,
            textColor=accent,
            spaceBefore=10,
            spaceAfter=1,
        ),
        "item": ParagraphStyle("item", parent=base, fontName=tpl.pdf_bold, spaceAfter=0),
        "meta": ParagraphStyle("meta", parent=base, fontSize=size - 1, textColor=colors.HexColor("#4B5563")),
        "bullet": ParagraphStyle("bullet", parent=base, leftIndent=12, bulletIndent=2, spaceAfter=1),
    }
    story: list[Any] = [Paragraph(_safe(content.get("full_name") or ""), styles["name"])]
    if content.get("headline"):
        story.append(Paragraph(_safe(content["headline"]), styles["headline"]))
    if contact := _contact_line(content):
        story.append(Paragraph(_safe(contact), styles["contact"]))

    def heading(key: str) -> None:
        story.append(Paragraph(SECTION_TITLES[key].upper(), styles["section"]))
        story.append(HRFlowable(width="100%", thickness=0.6, color=accent, spaceAfter=4))

    if content.get("summary"):
        heading("summary")
        story.append(Paragraph(_safe(content["summary"]), base))
    if content.get("experiences"):
        heading("experiences")
        for exp in content["experiences"]:
            story.append(
                Paragraph(
                    _safe(" — ".join(v for v in (exp.get("title"), exp.get("company")) if v)), styles["item"]
                )
            )
            if meta := "  |  ".join(v for v in (_period(exp), exp.get("location")) if v):
                story.append(Paragraph(_safe(meta), styles["meta"]))
            for bullet in exp.get("bullets") or []:
                story.append(Paragraph(_safe(bullet), styles["bullet"], bulletText="•"))
            story.append(Spacer(1, 4))
    if content.get("education"):
        heading("education")
        for edu in content["education"]:
            story.append(
                Paragraph(
                    _safe(" — ".join(v for v in (edu.get("degree"), edu.get("school")) if v)), styles["item"]
                )
            )
            if period := _period(edu):
                story.append(Paragraph(_safe(period), styles["meta"]))
            if edu.get("details"):
                story.append(Paragraph(_safe(edu["details"]), base))
            story.append(Spacer(1, 3))
    if content.get("skills"):
        heading("skills")
        story.append(Paragraph(_safe(", ".join(content["skills"])), base))
    if content.get("languages"):
        heading("languages")
        languages = ", ".join(
            f"{lang.get('name')} ({lang.get('level')})" if lang.get("level") else lang.get("name", "")
            for lang in content["languages"]
        )
        story.append(Paragraph(_safe(languages), base))
    for key in ("certifications", "interests"):
        if content.get(key):
            heading(key)
            story.append(Paragraph(_safe(", ".join(content[key])), base))

    buffer = io.BytesIO()
    margin = tpl.margin_cm * cm
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=margin, bottomMargin=margin,
                      title=f"CV — {content.get('full_name', '')}", author=content.get("full_name", "")).build(story)  # fmt: skip
    return buffer.getvalue()


def letter_pdf(text: str, sender: dict[str, str]) -> bytes:
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=11, leading=16, spaceAfter=10)
    head = ParagraphStyle("head", parent=base, spaceAfter=0, leading=14)
    story: list[Any] = [
        Paragraph(_safe(line), head)
        for line in (sender.get("name"), sender.get("email"), sender.get("phone"), sender.get("location"))
        if line
    ]
    story.append(Spacer(1, 22))
    story += [Paragraph(_safe(block.strip()), base) for block in text.split("\n\n") if block.strip()]
    buffer = io.BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=2.5 * cm, rightMargin=2.5 * cm, topMargin=2.5 * cm, bottomMargin=2.5 * cm,
                      title="Lettre de motivation", author=sender.get("name", "")).build(story)  # fmt: skip
    return buffer.getvalue()

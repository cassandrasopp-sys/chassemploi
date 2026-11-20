"""Usages de CV par pays : ce qui change entre un CV pour la France, la Belgique, le Luxembourg, la Suisse…

Ces règles s'appliquent **à l'export** (PDF et DOCX), sans jamais modifier le contenu saisi :
langue des intitulés de rubriques, informations personnelles affichées, ordre des rubriques,
écriture des niveaux de langue. Elles ne traduisent pas le texte rédigé par l'utilisatrice : pour
un pays dont la langue de travail n'est pas le français, l'interface le signale.

Sources : usages de recrutement couramment documentés (services publics de l'emploi, guides
EURES). Ce sont des repères, pas des obligations ; chaque règle est affichée dans CV Studio pour
que l'utilisatrice reste maîtresse de ses choix.

Principe de prudence : une information personnelle n'est affichée que si elle a été renseignée
dans le profil ET si les usages du pays l'attendent. Rien n'est jamais déduit ni ajouté.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SECTION_TITLES: dict[str, dict[str, str]] = {
    "fr": {
        "summary": "Profil",
        "education": "Formation",
        "experience_projects": "Expérience et projets",
        "experiences": "Expérience professionnelle",
        "projects": "Projets",
        "skills": "Compétences",
        "qualities": "Qualités",
        "languages": "Langues",
        "certifications": "Certifications",
        "interests": "Centres d'intérêt",
        "present": "Présent",
        "nationality": "Nationalité",
        "birth_date": "Date de naissance",
        "work_permit": "Autorisation de travail",
        "skills_other": "Autres",
    },
    "en": {
        "summary": "Profile",
        "education": "Education",
        "experience_projects": "Experience and projects",
        "experiences": "Professional experience",
        "projects": "Projects",
        "skills": "Skills",
        "qualities": "Personal qualities",
        "languages": "Languages",
        "certifications": "Certifications",
        "interests": "Interests",
        "present": "Present",
        "nationality": "Nationality",
        "birth_date": "Date of birth",
        "work_permit": "Work permit",
        "skills_other": "Other",
    },
}

# Niveaux CECRL : libellé ajouté quand le pays attend des niveaux explicites.
CEFR_LABELS = {
    "fr": {"A1": "A1 – débutant", "A2": "A2 – élémentaire", "B1": "B1 – intermédiaire", "B2": "B2 – avancé",
           "C1": "C1 – autonome", "C2": "C2 – maîtrise", "NATIF": "langue maternelle"},
    "en": {"A1": "A1 – beginner", "A2": "A2 – elementary", "B1": "B1 – intermediate", "B2": "B2 – upper intermediate",
           "C1": "C1 – advanced", "C2": "C2 – proficient", "NATIF": "native"},
}  # fmt: skip


@dataclass(frozen=True)
class CountryConvention:
    code: str
    label: str
    language: str  # langue des intitulés de rubriques
    #: Informations personnelles à afficher si renseignées (dans cet ordre).
    personal_fields: tuple[str, ...] = ()
    #: Niveaux de langue écrits avec l'échelle CECRL (« B2 – avancé »).
    cefr_levels: bool = False
    #: Rubrique « Langues » remontée juste après le profil (pays où elle est décisive).
    languages_first: bool = False
    max_pages: int = 1
    #: Repères affichés à l'utilisatrice dans CV Studio.
    notes: tuple[str, ...] = field(default_factory=tuple)
    #: Langue de travail habituelle, si elle n'est pas le français.
    working_language_note: str | None = None


CONVENTIONS: dict[str, CountryConvention] = {
    "FR": CountryConvention(
        code="FR",
        label="France",
        language="fr",
        notes=(
            "Une page pour un profil junior.",
            "Pas de date de naissance, de nationalité ni de situation familiale : ces mentions sont déconseillées "
            "et ne peuvent pas fonder une décision de recrutement.",
            "Photo facultative et de moins en moins attendue.",
        ),
    ),
    "BE": CountryConvention(
        code="BE",
        label="Belgique",
        language="fr",
        personal_fields=("work_permit",),
        cefr_levels=True,
        notes=(
            "Une à deux pages ; une page reste préférable pour un premier poste.",
            "Niveaux de langue précisés (échelle européenne) : le néerlandais est un atout, même scolaire.",
            "Autorisation de travail indiquée si vous l'avez renseignée.",
        ),
        working_language_note="À Bruxelles et en Flandre, vérifiez si l'offre attend un CV en néerlandais ou en anglais.",
    ),
    "LU": CountryConvention(
        code="LU",
        label="Luxembourg",
        language="fr",
        personal_fields=("nationality", "work_permit"),
        cefr_levels=True,
        languages_first=True,
        max_pages=2,
        notes=(
            "Les langues sont décisives : rubrique placée juste après le profil, avec niveaux européens.",
            "Nationalité et autorisation de travail indiquées si vous les avez renseignées "
            "(utile pour un poste de frontalier ou hors Union européenne).",
            "Deux pages acceptées.",
        ),
        working_language_note="Selon l'employeur, le CV est attendu en français, en anglais ou en allemand.",
    ),
    "CH": CountryConvention(
        code="CH",
        label="Suisse",
        language="fr",
        personal_fields=("nationality", "work_permit", "birth_date"),
        cefr_levels=True,
        max_pages=2,
        notes=(
            "En Suisse, les informations personnelles sont d'usage : nationalité, permis de travail et date de "
            "naissance sont affichés si vous les avez renseignés.",
            "Niveaux de langue précisés avec l'échelle européenne.",
            "Deux pages acceptées ; une photo professionnelle est souvent attendue (non gérée ici).",
        ),
        working_language_note="En Suisse alémanique, le CV est attendu en allemand.",
    ),
}

# Autres pays : rubriques en anglais, aucune information personnelle (usages anglo-saxons).
DEFAULT_CONVENTION = CountryConvention(
    code="XX",
    label="Autre pays",
    language="en",
    cefr_levels=True,
    notes=(
        "Intitulés de rubriques en anglais.",
        "Aucune information personnelle (âge, nationalité, photo), selon les usages internationaux.",
    ),
    working_language_note="Le texte saisi reste en français : faites-le traduire (adaptation IA) avant d'envoyer.",
)


def convention_for(country: str | None) -> CountryConvention:
    """Usages du pays (code ISO-2), ou usages internationaux en anglais pour un pays non répertorié."""
    if country and country.upper() in CONVENTIONS:
        return CONVENTIONS[country.upper()]
    if country:
        return CountryConvention(**{**DEFAULT_CONVENTION.__dict__, "code": country.upper()})
    return CONVENTIONS["FR"]


def titles(convention: CountryConvention) -> dict[str, str]:
    return SECTION_TITLES[convention.language]


def language_level(level: str, convention: CountryConvention) -> str:
    """Écrit un niveau de langue selon le pays. Un niveau libre (« Professionnel ») est conservé tel quel."""
    raw = (level or "").strip()
    if not convention.cefr_levels:
        return raw
    key = raw.upper()
    if key in ("NATIF", "NATIVE", "LANGUE MATERNELLE", "MATERNELLE"):
        key = "NATIF"
    return CEFR_LABELS[convention.language].get(key, raw)


def personal_lines(personal: dict[str, str], convention: CountryConvention) -> list[str]:
    """Lignes d'informations personnelles à afficher : renseignées ET attendues dans ce pays."""
    labels = titles(convention)
    return [
        f"{labels[key]} : {personal[key]}"
        for key in convention.personal_fields
        if (personal or {}).get(key, "").strip()
    ]


def as_dict(convention: CountryConvention) -> dict[str, object]:
    """Représentation renvoyée par l'API et affichée dans CV Studio."""
    return {
        "code": convention.code,
        "label": convention.label,
        "language": convention.language,
        "personal_fields": list(convention.personal_fields),
        "cefr_levels": convention.cefr_levels,
        "languages_first": convention.languages_first,
        "max_pages": convention.max_pages,
        "notes": list(convention.notes),
        "working_language_note": convention.working_language_note,
    }

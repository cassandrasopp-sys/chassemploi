"""Normalisation du texte des annonces : contrat, pays, expérience, langues, compétences, salaire.

Règle transversale : une information absente ou ambiguë reste `None`. Mieux vaut
un champ vide qu'une valeur devinée — les filtres impératifs et le score en
tiennent compte explicitement (« non précisé »).
"""

from __future__ import annotations

import hashlib
import html
import re
import unicodedata
from html.parser import HTMLParser

# --------------------------------------------------------------------------
# Texte
# --------------------------------------------------------------------------

_BLOCK_TAGS = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "tr", "section"}


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "li":
            self.parts.append("\n• ")
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(value: str | None) -> str:
    """Convertit du HTML (éventuellement doublement échappé, cas Greenhouse) en texte lisible."""
    if not value:
        return ""
    if "&lt;" in value and "<" not in value:
        value = html.unescape(value)
    parser = _TextExtractor()
    parser.feed(value)
    text = html.unescape("".join(parser.parts)).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    # « <li><p>texte</p></li> » : la puce et son texte restent sur la même ligne.
    text = re.sub(r"•\s*\n\s*", "• ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return "\n".join(line.strip() for line in text.splitlines()).strip()


def fold(value: str | None) -> str:
    """Minuscules sans accents, pour les comparaisons."""
    if not value:
        return ""
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()


def sha(*parts: object) -> str:
    return hashlib.sha256("\x1f".join(str(p or "") for p in parts).encode("utf-8")).hexdigest()


_GENDER_MARKERS = re.compile(
    r"\(?\b[hfmwdx]\s*/\s*[hfmwdx](\s*/\s*[hfmwdx])?\b\)?|\(all genders\)", re.IGNORECASE
)


def fingerprint(title: str, company: str | None, city: str | None) -> str:
    """Empreinte inter-sources : même intitulé, même entreprise, même ville ⇒ même offre."""
    clean_title = re.sub(r"[^a-z0-9 ]", " ", fold(_GENDER_MARKERS.sub(" ", title)))
    clean_title = " ".join(clean_title.split())
    clean_company = re.sub(r"\b(sas|sa|sarl|srl|nv|gmbh|ag|group|groupe)\b", "", fold(company))
    clean_company = re.sub(r"[^a-z0-9]", "", clean_company)
    clean_city = re.sub(r"[^a-z]", "", re.sub(r"\(.*?\)|\d", "", fold(city)))
    return sha(clean_title, clean_company, clean_city)


# --------------------------------------------------------------------------
# Contrat, pays, mode de travail
# --------------------------------------------------------------------------

# L'ordre compte : les motifs les plus spécifiques d'abord (« CDI intérimaire » ⇒ intérim).
_CONTRACT_PATTERNS: list[tuple[str, str]] = [
    ("internship", r"\bstage\b|\bstagiaire\b|\bintern(ship)?\b|\bpraktik"),
    ("apprenticeship", r"alternance|apprentissage|apprenti|contrat pro|professionnalisation|werkstudent"),
    ("interim", r"interim|travail temporaire|\btemp\b|mission d'interim"),
    ("freelance", r"freelance|independant|portage salarial|contractor"),
    ("cdd", r"\bcdd\b|duree determinee|fixed[- ]term|temporary|befristet(?!.*un)|bepaalde duur"),
    (
        "cdi",
        r"\bcdi\b|duree indeterminee|permanent|unbefristet|onbepaalde duur|indefinite|open[- ]ended",
    ),
]


def normalize_contract(raw: str | None) -> str | None:
    text = fold(raw)
    if not text:
        return None
    for contract, pattern in _CONTRACT_PATTERNS:
        if re.search(pattern, text):
            return contract
    return None


_COUNTRY_NAMES: dict[str, str] = {
    "france": "FR", "belgique": "BE", "belgium": "BE", "belgie": "BE", "luxembourg": "LU",
    "suisse": "CH", "switzerland": "CH", "schweiz": "CH", "allemagne": "DE", "germany": "DE",
    "deutschland": "DE", "pays-bas": "NL", "netherlands": "NL", "nederland": "NL", "espagne": "ES",
    "spain": "ES", "italie": "IT", "italy": "IT", "portugal": "PT", "irlande": "IE", "ireland": "IE",
    "royaume-uni": "GB", "united kingdom": "GB", "uk": "GB", "etats-unis": "US", "united states": "US",
    "usa": "US", "canada": "CA", "autriche": "AT", "austria": "AT", "monaco": "MC", "pologne": "PL",
    "poland": "PL",
}  # fmt: skip
_ISO2 = set(_COUNTRY_NAMES.values())


def normalize_country(value: str | None) -> str | None:
    """Accepte un code ISO-2 ou un nom de pays ; cherche aussi en fin de libellé (« Paris, France »)."""
    if not value:
        return None
    stripped = value.strip()
    if len(stripped) == 2 and stripped.upper() in _ISO2:
        return stripped.upper()
    folded = fold(stripped)
    if folded in _COUNTRY_NAMES:
        return _COUNTRY_NAMES[folded]
    for part in reversed([p.strip() for p in re.split(r"[,/|\-–]", folded)]):
        if part in _COUNTRY_NAMES:
            return _COUNTRY_NAMES[part]
    return None


def detect_work_mode(text: str | None) -> str | None:
    folded = fold(text)
    if not folded:
        return None
    if re.search(
        r"full[- ]remote|100 ?% (remote|teletravail)|teletravail (total|complet)|fully remote", folded
    ):
        return "remote"
    if re.search(r"hybrid|teletravail|remote|home ?office|travail a distance", folded):
        return "hybrid"
    return None


# --------------------------------------------------------------------------
# Expérience
# --------------------------------------------------------------------------

_YEARS = r"(?:ans?|annees?|years?|yrs?|jahre?n?|jaar)"
_EXP_RANGE = re.compile(rf"(\d{{1,2}})\s*(?:a|-|–|et|to|bis|tot)\s*(\d{{1,2}})\s*{_YEARS}")
_EXP_MIN = re.compile(
    rf"(?:minimum|a[u ]? ?minima|au moins|at least|min\.?|plus de|more than|mindestens)\s*(?:de\s*|d')?(\d{{1,2}})\s*{_YEARS}"
    rf"|(\d{{1,2}})\s*\+?\s*{_YEARS}\s*(?:minimum|d'?\s*exp|of\s+(?:\w+\s+)?exp|experience|berufserfahrung|ervaring)"
    rf"|experience\s*(?:de|d'au moins|of|:)?\s*(\d{{1,2}})\s*\+?\s*{_YEARS}"
)
_EXP_JUNIOR = re.compile(
    r"debutante? accepte|jeune diplome|premiere experience|first experience|entry[- ]level|graduate|"
    r"sortie d'ecole|recent graduate"
)


def extract_experience(text: str | None) -> tuple[int | None, int | None, str | None]:
    """Retourne (min, max, extrait). Aucune valeur si l'annonce reste vague."""
    folded = fold(text)
    if not folded:
        return None, None, None
    if match := _EXP_RANGE.search(folded):
        low, high = int(match.group(1)), int(match.group(2))
        if low <= high <= 25:
            return low, high, match.group(0)
    if match := _EXP_MIN.search(folded):
        years = int(next(g for g in match.groups() if g))
        if years <= 25:
            return years, None, match.group(0)
    if match := _EXP_JUNIOR.search(folded):
        return 0, 2, match.group(0)
    return None, None, None


# --------------------------------------------------------------------------
# Langues
# --------------------------------------------------------------------------

_LANGUAGE_TERMS: dict[str, str] = {
    "fr": r"francais|french|francophone|franzosisch",
    "en": r"anglais|english|englisch|engels",
    "nl": r"neerlandais|dutch|nederlands|flamand",
    "de": r"allemand|german|deutsch(?!land)",
    "lb": r"luxembourgeois|luxembourgish|letzebuergesch",
    "it": r"italien(?!ne)|italian",
    "es": r"espagnol|spanish",
}
_LEVEL_EXPLICIT = re.compile(r"\b([abc][12])\b")
_LEVEL_FLUENT = re.compile(
    r"courant|fluent|bilingue|bilingual|native|maternelle|verhandlungssicher|fliessend|excellent"
)
_LEVEL_WORKING = re.compile(
    r"professionnel|operationnel|working|proficien|bon niveau|good|maitrise|solide|technique"
)
_OPTIONAL = re.compile(
    r"un plus|atout|apprecie|souhaite|nice to have|is a plus|would be a plus|bonus|ideal|notions|basic"
)

CEFR_ORDER = ["A1", "A2", "B1", "B2", "C1", "C2"]


def extract_languages(text: str | None) -> list[dict[str, object]]:
    """Repère les exigences linguistiques phrase par phrase.

    Le niveau n'est renseigné que s'il est explicite (CECRL) ou clairement
    qualifié (« courant » ≈ C1, « professionnel » ≈ B2).
    """
    if not text:
        return []
    found: dict[str, dict[str, object]] = {}
    for sentence in re.split(r"(?<=[.!?;])\s+|\n", text):
        folded = fold(sentence)
        if len(folded) > 400:
            continue
        for code, pattern in _LANGUAGE_TERMS.items():
            if not re.search(rf"\b(?:{pattern})\b", folded):
                continue
            level: str | None = None
            if explicit := _LEVEL_EXPLICIT.search(folded):
                level = explicit.group(1).upper()
            elif _LEVEL_FLUENT.search(folded):
                level = "C1"
            elif _LEVEL_WORKING.search(folded):
                level = "B2"
            required = not _OPTIONAL.search(folded)
            current = found.get(code)
            # On retient la mention la plus exigeante pour une même langue.
            if (
                current is None
                or (required and not current["required"])
                or _level_rank(level)
                > _level_rank(
                    current["level"]  # type: ignore[arg-type]
                )
            ):
                found[code] = {
                    "language": code,
                    "level": level,
                    "required": required,
                    "evidence": " ".join(sentence.split())[:220],
                }
    return list(found.values())


def _level_rank(level: str | None) -> int:
    return CEFR_ORDER.index(level) if level in CEFR_ORDER else -1


_STOPWORDS = {
    "fr": {
        "le",
        "la",
        "les",
        "des",
        "et",
        "pour",
        "vous",
        "nous",
        "dans",
        "avec",
        "une",
        "est",
        "sur",
        "votre",
    },
    "en": {
        "the",
        "and",
        "you",
        "our",
        "with",
        "for",
        "will",
        "are",
        "your",
        "this",
        "that",
        "have",
        "of",
        "to",
    },
    "nl": {
        "de",
        "het",
        "een",
        "en",
        "van",
        "voor",
        "met",
        "je",
        "wij",
        "bij",
        "zijn",
        "onze",
        "jouw",
        "naar",
    },
    "de": {
        "der",
        "die",
        "das",
        "und",
        "mit",
        "fur",
        "wir",
        "sie",
        "ist",
        "du",
        "bei",
        "deine",
        "unser",
        "ein",
    },
}


def detect_text_language(text: str | None) -> str | None:
    """Langue de rédaction de l'annonce, par comptage de mots-outils (fr/en/nl/de)."""
    words = re.findall(r"[a-z]+", fold(text))[:600]
    if len(words) < 40:
        return None
    scores = {lang: sum(1 for w in words if w in stop) for lang, stop in _STOPWORDS.items()}
    best = max(scores, key=lambda lang: scores[lang])
    ranked = sorted(scores.values(), reverse=True)
    # Exige une avance nette : les textes mixtes restent « non déterminés ».
    return best if ranked[0] >= 8 and ranked[0] >= ranked[1] * 1.3 else None


# --------------------------------------------------------------------------
# Compétences
# --------------------------------------------------------------------------

# libellé canonique → motif. Référentiel volontairement centré sur les métiers visés
# (SI, data/BI, Power Platform, gestion de projet, IoT) et complété par le profil.
SKILL_TAXONOMY: dict[str, str] = {
    "Power BI": r"power ?bi|\bpbi\b",
    "Power Apps": r"power ?apps?",
    "Power Automate": r"power ?automate|microsoft flow",
    "Power Platform": r"power ?platform",
    "Dataverse": r"dataverse",
    "SharePoint": r"share ?point",
    "Microsoft 365": r"microsoft 365|office 365|\bm365\b|\bo365\b",
    "Dynamics 365": r"dynamics ?365|\bd365\b",
    "DAX": r"\bdax\b",
    "SQL": r"\bsql\b|t-sql|pl/sql|postgresql|mysql|sql server",
    "Python": r"\bpython\b",
    "Java": r"\bjava\b(?! ?script)",
    "JavaScript": r"javascript|\bjs\b|typescript|node\.?js",
    "C#": r"c#|\.net\b|dotnet",
    "React": r"\breact(\.?js)?\b",
    "Angular": r"\bangular\b",
    "API REST": r"\bapis?\b|restful|web ?services?",
    "Git": r"\bgit(hub|lab)?\b",
    "Azure": r"\bazure\b",
    "AWS": r"\baws\b|amazon web services",
    "Docker": r"docker|kubernetes|\bk8s\b",
    "DevOps": r"devops|ci/cd|ci-cd",
    "Excel": r"\bexcel\b|\bvba\b",
    "Tableau": r"\btableau software\b|\btableau desktop\b",
    "Qlik": r"qlik",
    "ETL": r"\betl\b|\belt\b|talend|informatica|ssis|data ?factory",
    "Data Warehouse": r"data ?warehouse|entrepot de donnees|datawarehouse|snowflake|bigquery|databricks",
    "Business Intelligence": r"business intelligence|\bbi\b|decisionnel",
    "Data": r"data ?analys|analyse de donnees|data ?viz|datavisualisation|reporting|tableaux de bord|dashboard",
    "Modélisation de données": r"modelisation de donnees|data model",
    "Analyse fonctionnelle": r"analyse fonctionnelle|specifications? fonctionnelles?|functional analys|recueil des? besoins?",
    "AMOA": r"\bamoa\b|\bmoa\b|assistance a maitrise d'ouvrage|maitrise d'ouvrage",
    "Recette": r"\brecette\b|\buat\b|tests? fonctionnels?|plan de tests?",
    "UML / BPMN": r"\buml\b|\bbpmn\b|modelisation des processus",
    "Agile": r"agile|scrum|kanban|sprint",
    "Gestion de projet": r"gestion de projets?|pilotage de projets?|project management|chef de projet|\bpmo\b",
    "Jira": r"\bjira\b|confluence",
    "Automatisation des processus": r"automatisation|\brpa\b|uipath|workflow",
    "Transformation digitale": r"transformation (digitale|numerique)|digitali[sz]ation|digital transformation",
    "IoT": r"\biot\b|internet des objets|objets connectes|internet of things|\bmqtt\b|lorawan",
    "Systèmes embarqués": r"embarque|embedded|microcontroleur|\bstm32\b|arduino|raspberry",
    "SAP": r"\bsap\b",
    "Salesforce": r"salesforce",
    "ServiceNow": r"servicenow",
    "ITIL": r"\bitil\b",
    "Conduite du changement": r"conduite du changement|change management|accompagnement au changement",
    "Développement d'applications": r"developpement (d'applications?|logiciel|web)|software development|application development",
    # « SI » seul est exclu : il se confond avec la conjonction française.
    "Développement SI": r"systemes? d'information|developpement si\b|\bsi metiers?\b",
    "Linux": r"\blinux\b",
    "Machine Learning": r"machine learning|deep learning|\bia\b generative|\bllm\b",
}
_COMPILED_SKILLS = {name: re.compile(pattern) for name, pattern in SKILL_TAXONOMY.items()}


def extract_skills(text: str | None, extra_terms: list[str] | None = None) -> list[str]:
    """Compétences détectées dans un texte, dans l'ordre du référentiel puis des termes libres."""
    folded = fold(text)
    if not folded:
        return []
    found = [name for name, pattern in _COMPILED_SKILLS.items() if pattern.search(folded)]
    for term in extra_terms or []:
        folded_term = fold(term).strip()
        if (
            len(folded_term) >= 3
            and term not in found
            and re.search(rf"\b{re.escape(folded_term)}\b", folded)
        ):
            found.append(term)
    return found


def canonical_skill(skill: str) -> str:
    """Ramène une compétence du profil vers son libellé de référentiel quand il existe."""
    folded = fold(skill)
    for name, pattern in _COMPILED_SKILLS.items():
        if fold(name) == folded or pattern.fullmatch(folded) or pattern.search(folded):
            return name
    return skill.strip()


# --------------------------------------------------------------------------
# Salaire
# --------------------------------------------------------------------------

_CURRENCIES = {"€": "EUR", "eur": "EUR", "euro": "EUR", "euros": "EUR", "chf": "CHF", "£": "GBP", "gbp": "GBP",
               "$": "USD", "usd": "USD"}  # fmt: skip
_AMOUNT = re.compile(r"(\d{1,3}(?:[ ., ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)\s*(k)?", re.IGNORECASE)
_PERIODS: list[tuple[str, str]] = [
    ("hour", r"horaire|heure|hour|/ ?h\b|stunde"),
    ("day", r"journalier|/ ?jour|par jour|per day|\btjm\b|daily"),
    ("month", r"mensuel|/ ?mois|par mois|month|monat"),
    ("year", r"annuel|/ ?an\b|par an|year|annual|jahr|k€|k eur"),
]
# Bornes de vraisemblance d'un salaire annuel : au-delà, la valeur lue n'est pas un salaire.
_ANNUAL_BOUNDS = (10_000, 500_000)
ANNUAL_FACTORS = {"year": 1.0, "month": 12.0, "day": 218.0, "hour": 1607.0}


def _to_number(raw: str, kilo: bool) -> float | None:
    cleaned = raw.replace(" ", "").replace(" ", "")
    # « 40.000 » / « 40,000 » : séparateur de milliers ; « 12,50 » : décimales.
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", cleaned):
        cleaned = re.sub(r"[.,]", "", cleaned)
    else:
        cleaned = re.sub(r"[.,](?=\d{3}(\D|$))", "", cleaned).replace(",", ".")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return value * 1000 if kilo else value


def parse_salary(raw: str | None) -> dict[str, object] | None:
    """Analyse un libellé de rémunération structuré (champ salaire d'une source, jamais le texte libre).

    Retourne None si aucun montant plausible n'est identifié.
    """
    if not raw:
        return None
    folded = fold(raw)
    currency = next((code for sym, code in _CURRENCIES.items() if sym in folded), None)
    period = next((name for name, pattern in _PERIODS if re.search(pattern, folded)), None)
    months = 12.0
    if month_match := re.search(r"sur (\d{1,2}(?:[.,]\d+)?) mois", folded):
        months = float(month_match.group(1).replace(",", "."))
        folded = folded.replace(month_match.group(0), " ")
    amounts = [
        value
        for match in _AMOUNT.finditer(folded)
        if (value := _to_number(match.group(1), bool(match.group(2)))) is not None and value > 0
    ]
    if not amounts:
        return None
    low, high = min(amounts[:2]), max(amounts[:2])
    if period is None:
        # Sans période explicite, seule une valeur à l'échelle annuelle est interprétable.
        if not (_ANNUAL_BOUNDS[0] <= low <= _ANNUAL_BOUNDS[1]):
            return None
        period = "year"
    factor = months if period == "month" else ANNUAL_FACTORS[period]
    if not (_ANNUAL_BOUNDS[0] <= low * factor <= _ANNUAL_BOUNDS[1]):
        return None
    return {
        "min": low,
        "max": high if high != low else None,
        "currency": currency,
        "period": period,
        "annual_factor": factor,
    }

"""Schémas des sorties structurées demandées à Claude.

Types simples uniquement (les sorties structurées n'acceptent pas les contraintes
numériques) : les bornes sont appliquées côté serveur après réception.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

# --- Analyse d'une offre ------------------------------------------------


class DimensionAssessment(BaseModel):
    score: int = Field(description="Note de 0 à 100 pour cette dimension.")
    justification: str = Field(
        description="Une ou deux phrases factuelles appuyées sur l'annonce et le profil."
    )


class JobAnalysis(BaseModel):
    skills: DimensionAssessment
    experience: DimensionAssessment
    role: DimensionAssessment
    languages: DimensionAssessment
    contract_location: DimensionAssessment
    salary: DimensionAssessment
    summary: str = Field(description="Synthèse en 2 à 3 phrases : pourquoi l'offre correspond ou non.")
    matched_skills: list[str]
    missing_skills: list[str]
    strengths: list[str]
    risks: list[str]
    recommendations: list[str] = Field(description="Actions concrètes pour candidater ou progresser.")
    language_requirements: str = Field(
        description="Exigences linguistiques réelles de l'annonce, ou 'Non précisé'."
    )
    seniority: Literal["junior", "intermediaire", "senior", "non_precise"]
    is_cybersecurity_only: bool = Field(
        description="Vrai si le poste est exclusivement un métier de cybersécurité."
    )


# --- CV ------------------------------------------------------------------


class CVExperience(BaseModel):
    title: str
    company: str
    location: str
    start: str = Field(description="Date de début telle qu'écrite dans le CV, sinon chaîne vide.")
    end: str = Field(description="Date de fin telle qu'écrite dans le CV, sinon chaîne vide.")
    bullets: list[str]


class CVEducation(BaseModel):
    degree: str
    school: str
    start: str
    end: str
    details: str


class CVProject(BaseModel):
    title: str
    organization: str = Field(description="École, association ou cadre du projet, sinon chaîne vide.")
    start: str
    end: str
    bullets: list[str]


class CVSkillGroup(BaseModel):
    label: str = Field(
        description="Intitulé de catégorie tel qu'écrit dans le CV (« Langages », « Outils »)."
    )
    items: list[str]


class CVLanguage(BaseModel):
    name: str
    level: str


class CVContent(BaseModel):
    full_name: str
    headline: str
    email: str
    phone: str
    location: str
    linkedin: str
    summary: str
    experiences: list[CVExperience]
    education: list[CVEducation]
    skills: list[str]
    languages: list[CVLanguage]
    certifications: list[str]
    interests: list[str]
    projects: list[CVProject] = Field(description="Projets académiques ou personnels, distincts des emplois.")
    skill_groups: list[CVSkillGroup] = Field(
        description="Compétences regroupées par catégorie si le CV les présente ainsi."
    )
    qualities: list[str] = Field(description="Qualités personnelles listées dans le CV.")


class ParsedCV(BaseModel):
    content: CVContent
    missing_information: list[str] = Field(
        description="Informations attendues dans un CV mais absentes du document."
    )
    ats_issues: list[str] = Field(
        description="Problèmes de lisibilité par un ATS constatés dans le texte extrait."
    )
    improvement_suggestions: list[str]


class CVChange(BaseModel):
    section: Literal["headline", "summary", "experience", "skills", "education", "other"]
    kind: Literal["reformulation", "reorder", "keyword", "emphasis", "country_convention"]
    target: str = Field(description="Élément concerné, par exemple l'intitulé de l'expérience.")
    original: str = Field(description="Texte actuel exact, ou chaîne vide pour un ajout de mise en forme.")
    proposed: str
    reason: str
    alters_facts: bool = Field(
        description="Vrai si la proposition ajoute ou modifie un fait (compétence, date, chiffre, responsabilité)."
    )


class TailoredCV(BaseModel):
    changes: list[CVChange]
    ats_keywords: list[str] = Field(description="Mots-clés importants de l'annonce pour les ATS.")
    keywords_missing_from_cv: list[str] = Field(
        description="Mots-clés de l'annonce absents du CV ; à n'ajouter que si l'utilisatrice confirme les maîtriser."
    )
    country_conventions: list[str] = Field(description="Conventions de CV du pays de l'offre à respecter.")


class CoverLetterDraft(BaseModel):
    subject: str
    body: str = Field(
        description="Lettre complète, paragraphes séparés par une ligne vide, sans en-tête d'adresse."
    )
    facts_to_verify: list[str] = Field(
        description="Points que l'utilisatrice doit vérifier ou compléter avant envoi."
    )


class OutreachMessages(BaseModel):
    linkedin_note: str = Field(description="Note d'invitation LinkedIn, 300 caractères maximum.")
    linkedin_message: str
    email_subject: str
    email_body: str


# --- Recherche (contacts, entreprises) -------------------------------------


class FoundContact(BaseModel):
    kind: Literal["person", "hr_email", "careers_page"]
    name: str = Field(description="Nom complet, ou chaîne vide pour un contact générique.")
    role: str
    email: str = Field(
        description="Adresse lue telle quelle dans une source, sinon chaîne vide. Ne jamais déduire."
    )
    url: str = Field(description="Profil ou page publique du contact, sinon chaîne vide.")
    source_url: str = Field(description="URL de la page où l'information a été trouvée.")
    confidence: Literal["high", "medium", "low"]
    note: str


class ContactSearchResult(BaseModel):
    contacts: list[FoundContact]
    summary: str


class SourcedStatement(BaseModel):
    nature: Literal["fait_verifie", "opinion", "estimation"]
    statement: str
    source_url: str


class CompanyReputation(BaseModel):
    overview: str
    statements: list[SourcedStatement]
    working_conditions: list[SourcedStatement]
    caveats: list[str] = Field(
        description="Limites de l'analyse : sources manquantes, données anciennes, etc."
    )

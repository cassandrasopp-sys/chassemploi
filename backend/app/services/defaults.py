"""Valeurs initiales du profil et des critères, issues du cahier des charges.

Ces données ne servent qu'à l'initialisation d'un compte : tout est ensuite
modifiable depuis l'interface. Aucune date ni certification n'est présumée —
les champs inconnus restent vides.
"""

from __future__ import annotations

from typing import Any

DEFAULT_WEIGHTS: dict[str, int] = {
    "skills": 30,
    "experience": 20,
    "role": 20,
    "languages": 10,
    "contract_location": 10,
    "salary": 10,
}

INITIAL_PROFILE: dict[str, Any] = {
    "headline": "Future ingénieure ISEN Méditerranée — digitalisation, Power Platform, data & SI",
    "summary": (
        "Future ingénieure diplômée de l'ISEN Méditerranée, avec une expérience en alternance à la "
        "SNCF Voyageurs sur des outils de digitalisation et d'analyse métier."
    ),
    "skills": [
        "Développement d'applications",
        "Microsoft Power Apps",
        "Power Platform",
        "Power BI",
        "SharePoint",
        "Automatisation des processus",
        "Analyse fonctionnelle",
        "Conception de solutions métiers",
        "Développement SI",
        "Data",
        "Business Intelligence",
        "Gestion de projets techniques",
        "IoT",
        "Transformation digitale",
    ],
    "experiences": [
        {
            "title": "Alternante — outils de digitalisation et d'analyse métier",
            "company": "SNCF Voyageurs",
            "location": "",
            "start": "",
            "end": "",
            "description": "Conception et développement d'outils de digitalisation et d'analyse métier.",
        }
    ],
    "education": [
        {
            "degree": "Diplôme d'ingénieur (en cours)",
            "school": "ISEN Méditerranée",
            "start": "",
            "end": "",
            "description": "",
        }
    ],
    "certifications": [],
    "languages": [{"name": "Français", "level": "natif"}, {"name": "Anglais", "level": "B2"}],
}

INITIAL_CRITERIA: dict[str, Any] = {
    "target_roles": [
        "Ingénieure études et développement SI",
        "Développeuse logiciel",
        "Consultante Power Platform",
        "Power Apps Developer",
        "Power BI Developer",
        "Data Analyst",
        "BI Analyst",
        "Business Analyst IT",
        "Analyste fonctionnelle",
        "Consultante AMOA",
        "Consultante MOA",
        "PMO",
        "Cheffe de projet IT junior",
        "IT Project Coordinator",
        "Ingénieure digitalisation",
        "Consultante transformation digitale",
        "Consultante SI",
        "Ingénieure IoT",
        "IoT Solutions Engineer",
    ],
    # Requêtes envoyées aux sources à recherche par mots-clés (France Travail, Adzuna, Le Forem).
    "search_keywords": [
        "Power Platform",
        "Power Apps",
        "Power BI",
        "Data Analyst",
        "Business Analyst",
        "Analyste fonctionnel",
        "AMOA",
        "PMO",
        "Chef de projet IT",
        "Ingénieur études et développement",
        "Consultant SI",
        "Transformation digitale",
        "IoT",
    ],
    # Métiers exclusivement cybersécurité écartés (cf. cahier des charges).
    "excluded_keywords": [
        "cybersécurité",
        "cybersecurity",
        "cyber sécurité",
        "pentest",
        "pentester",
        "SOC analyst",
        "analyste SOC",
        "RSSI",
        "security engineer",
        "ingénieur sécurité",
    ],
    "countries": [
        {
            "code": "FR",
            "label": "France",
            "contracts": ["cdi", "cdd"],
            "min_salary_eur": 40000,
            "priority": 1,
        },
        {"code": "BE", "label": "Belgique", "contracts": ["cdi"], "min_salary_eur": None, "priority": 1},
        {"code": "LU", "label": "Luxembourg", "contracts": ["cdi"], "min_salary_eur": None, "priority": 1},
        {"code": "CH", "label": "Suisse", "contracts": ["cdi"], "min_salary_eur": None, "priority": 2},
    ],
    "experience_min_years": 0,
    "experience_max_years": 5,
    "weights": DEFAULT_WEIGHTS,
    "enabled_sources": {
        "france_travail": True,
        "adzuna": True,
        "forem": True,
        "greenhouse": True,
        "lever": True,
        "smartrecruiters": True,
        "recruitee": True,
        "arbeitnow": False,
    },
    # Tableaux d'offres publics suivis ; liste modifiable dans Paramètres > Sources.
    # Les identifiants ci-dessous ont été vérifiés contre les API publiques lors de la mise en place.
    "ats_boards": {
        "greenhouse": ["datadog", "mirakl", "algolia", "dataiku"],
        "lever": ["swile", "malt", "brevo", "contentsquare"],
        "smartrecruiters": ["Devoteam", "SopraSteria1", "Wavestone1", "Talan", "Alten", "Scalian"],
        "recruitee": [],
    },
    "alert_min_score": 75,
}

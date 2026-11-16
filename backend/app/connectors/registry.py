"""Registre des connecteurs et catalogue des sources étudiées mais non intégrées."""

from __future__ import annotations

from app.connectors.ats_boards import (
    GreenhouseConnector,
    LeverConnector,
    RecruiteeConnector,
    SmartRecruitersConnector,
)
from app.connectors.base import Connector
from app.connectors.france_travail import FranceTravailConnector
from app.connectors.public_feeds import AdzunaConnector, ArbeitnowConnector, ForemConnector
from app.core.config import Settings

CONNECTOR_CLASSES: list[type[Connector]] = [
    FranceTravailConnector,
    AdzunaConnector,
    ForemConnector,
    GreenhouseConnector,
    LeverConnector,
    SmartRecruitersConnector,
    RecruiteeConnector,
    ArbeitnowConnector,
]


def build_connectors(settings: Settings) -> dict[str, Connector]:
    return {cls.key: cls(settings) for cls in CONNECTOR_CLASSES}


# Sources citées au cahier des charges pour lesquelles aucune intégration automatisée
# n'est activée : pas d'API publique, ou accès réservé à des partenaires, ou collecte
# automatisée interdite par les conditions d'utilisation. Elles restent accessibles en
# « candidature assistée » : l'offre est ajoutée manuellement via son URL.
UNAVAILABLE_SOURCES: list[dict[str, str]] = [
    {
        "key": "linkedin",
        "label": "LinkedIn Jobs",
        "reason": "Pas d'API publique de recherche d'offres ; le scraping est interdit par les conditions "
        "d'utilisation. Ajout manuel par URL uniquement.",
    },
    {
        "key": "indeed",
        "label": "Indeed",
        "reason": "L'API de recherche d'offres n'est plus ouverte aux nouveaux éditeurs ; collecte automatisée "
        "interdite. Ajout manuel par URL uniquement.",
    },
    {
        "key": "apec",
        "label": "APEC",
        "reason": "Aucune API publique documentée ; accès réservé à des partenariats. Ajout manuel par URL.",
    },
    {
        "key": "wttj",
        "label": "Welcome to the Jungle",
        "reason": "API réservée aux entreprises clientes (gestion de leurs propres offres). Ajout manuel par URL.",
    },
    {
        "key": "eures",
        "label": "EURES",
        "reason": "Pas d'API publique pour les candidats ; l'échange de données est réservé aux services "
        "publics de l'emploi membres.",
    },
    {
        "key": "moovijob",
        "label": "Moovijob",
        "reason": "Aucune API publique documentée. Ajout manuel par URL.",
    },
    {
        "key": "jobs_lu",
        "label": "jobs.lu",
        "reason": "Aucune API publique documentée. Ajout manuel par URL.",
    },
    {
        "key": "actiris",
        "label": "Actiris",
        "reason": "Aucune API publique ouverte identifiée pour les offres. Ajout manuel par URL.",
    },
    {
        "key": "vdab",
        "label": "VDAB",
        "reason": "API ouverte aux partenaires sur demande d'accès (clé à obtenir auprès du VDAB) ; "
        "connecteur à ajouter une fois l'accès accordé.",
    },
]

"""Données publiques de référence : taux de change BCE et indices de niveau des prix Eurostat.

Les valeurs sont mises en cache en base avec leur date de récupération. En cas
d'indisponibilité de la source et de cache vide, la fonction retourne None :
aucune valeur de repli n'est codée en dur.
"""

from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from datetime import timedelta
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow
from app.models import DataCache

logger = logging.getLogger(__name__)

ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
EUROSTAT_URL = "https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_ppp_ind"
EUROSTAT_BROWSER = "https://ec.europa.eu/eurostat/databrowser/view/prc_ppp_ind/default/table"

PRICE_CATEGORIES = {
    "A01": "Consommation individuelle (ensemble)",
    "A0104": "Logement, eau, électricité, gaz",
    "A0107": "Transports",
    "A0101": "Alimentation et boissons non alcoolisées",
}


def _cached(db: Session, key: str, max_age: timedelta, loader) -> tuple[dict[str, Any] | None, Any]:
    """Retourne (valeur, date de récupération). Sert le cache périmé si la source est en panne."""
    row = db.get(DataCache, key)
    if row and utcnow() - row.fetched_at < max_age:
        return row.value, row.fetched_at
    try:
        value = loader()
    except (httpx.HTTPError, ValueError, KeyError, ET.ParseError) as exc:
        logger.warning("Source publique %s indisponible : %s", key, exc)
        return (row.value, row.fetched_at) if row else (None, None)
    if row:
        row.value, row.fetched_at = value, utcnow()
    else:
        row = DataCache(key=key, value=value, fetched_at=utcnow())
        db.add(row)
    db.commit()
    return value, row.fetched_at


def _http() -> httpx.Client:
    settings = get_settings()
    return httpx.Client(
        timeout=settings.http_timeout_seconds, headers={"User-Agent": settings.http_user_agent}
    )


def _load_ecb() -> dict[str, Any]:
    with _http() as client:
        response = client.get(ECB_URL)
        response.raise_for_status()
    root = ET.fromstring(response.text)
    rates: dict[str, float] = {}
    date = None
    for node in root.iter():
        if node.tag.endswith("Cube") and "time" in node.attrib:
            date = node.attrib["time"]
        if node.tag.endswith("Cube") and "currency" in node.attrib:
            rates[node.attrib["currency"]] = float(node.attrib["rate"])
    if not rates:
        raise ValueError("flux BCE vide")
    return {"date": date, "rates": rates}


def eur_rate(db: Session, currency: str | None) -> float | None:
    """Valeur en euros d'une unité de `currency` (taux de référence BCE du jour)."""
    if not currency:
        return None
    if currency.upper() == "EUR":
        return 1.0
    data, _ = _cached(db, "ecb_rates", timedelta(hours=24), _load_ecb)
    rate = (data or {}).get("rates", {}).get(currency.upper())
    return 1.0 / rate if rate else None


def fx_info(db: Session) -> dict[str, Any] | None:
    data, fetched_at = _cached(db, "ecb_rates", timedelta(hours=24), _load_ecb)
    if not data:
        return None
    return {"date": data["date"], "rates": data["rates"], "fetched_at": fetched_at, "source_url": ECB_URL}


def _load_price_levels(countries: list[str]) -> dict[str, Any]:
    params: list[tuple[str, Any]] = [("format", "JSON"), ("lang", "FR"), ("na_item", "PLI_EU27_2020"),
                                     ("lastTimePeriod", "1")]  # fmt: skip
    params += [("ppp_cat", cat) for cat in PRICE_CATEGORIES]
    params += [("geo", country) for country in countries]
    with _http() as client:
        response = client.get(EUROSTAT_URL, params=params)
        response.raise_for_status()
    data = response.json()
    dims = data["dimension"]
    cat_index, geo_index = dims["ppp_cat"]["category"]["index"], dims["geo"]["category"]["index"]
    year = next(iter(dims["time"]["category"]["index"]))
    n_geo = len(geo_index)
    values: dict[str, dict[str, float]] = {}
    # JSON-stat : l'indice linéaire suit l'ordre des dimensions (… ppp_cat, geo, time).
    for cat, ci in cat_index.items():
        for geo, gi in geo_index.items():
            value = data["value"].get(str(ci * n_geo + gi))
            if value is not None:
                values.setdefault(geo, {})[cat] = value
    return {"year": year, "values": values, "updated": data.get("updated")}


def price_levels(db: Session, countries: list[str]) -> dict[str, Any] | None:
    """Indices de niveau des prix (UE27 = 100) par pays et par catégorie de dépenses."""
    wanted = sorted(set(countries))
    key = "eurostat_pli_" + "_".join(wanted)
    data, fetched_at = _cached(db, key, timedelta(days=7), lambda: _load_price_levels(wanted))
    if not data:
        return None
    return {**data, "fetched_at": fetched_at, "categories": PRICE_CATEGORIES, "source_url": EUROSTAT_BROWSER}

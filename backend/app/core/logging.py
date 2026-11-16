"""Journalisation structurée sans données personnelles.

Un filtre masque les adresses email et les jetons qui se glisseraient dans un
message : les logs peuvent ainsi être centralisés sans exposer de données
sensibles (exigence RGPD du cahier des charges).
"""

from __future__ import annotations

import logging
import re

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_SECRET = re.compile(r"(sk-ant-[\w-]{6})[\w-]+|(Bearer\s+)[\w.\-]+", re.IGNORECASE)


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = _EMAIL.sub("[email]", message)
        redacted = _SECRET.sub(lambda m: (m.group(1) or m.group(2) or "") + "[masqué]", redacted)
        if redacted != message:
            record.msg, record.args = redacted, ()
        return True


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s — %(message)s"))
    handler.addFilter(RedactFilter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level.upper())
    # httpx journalise les URL complètes (paramètres compris) au niveau INFO.
    logging.getLogger("httpx").setLevel(logging.WARNING)

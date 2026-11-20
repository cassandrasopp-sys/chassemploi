"""Fonctions IA du CV Studio et du Recruiter Finder : structuration, adaptation, lettres, messages."""

from __future__ import annotations

import json
from typing import Any

from app.ai import prompts
from app.ai.client import structured
from app.ai.schemas import CoverLetterDraft, OutreachMessages, ParsedCV, TailoredCV
from app.models import Job, Profile, SearchCriteria


def parse_cv(text: str) -> tuple[ParsedCV, str]:
    return structured(ParsedCV, system=prompts.CV_PARSE_SYSTEM, user=f"<cv>\n{text}\n</cv>")


def tailor_cv(content: dict[str, Any], job: Job, convention: Any | None = None) -> tuple[TailoredCV, str]:
    """Propose des modifications du CV pour une offre, en tenant compte des usages du pays de l'offre.

    Les usages (`cv_conventions`) sont déjà appliqués à l'export pour la forme ; ils sont fournis
    ici pour que les propositions de fond (longueur, ordre, mise en avant des langues) y soient
    cohérentes.
    """
    usages = ""
    if convention is not None:
        usages = (
            f'\n\n<usages_du_pays pays="{convention.label}">\n- '
            + "\n- ".join(convention.notes)
            + (f"\n- {convention.working_language_note}" if convention.working_language_note else "")
            + "\n</usages_du_pays>"
        )
    user = (
        f"<cv_structure>\n{json.dumps(content, ensure_ascii=False, indent=1)}\n</cv_structure>\n\n"
        f"<offre>\n{prompts.job_block(job)}\n</offre>{usages}"
    )
    return structured(TailoredCV, system=prompts.CV_TAILOR_SYSTEM, user=user, effort="high")


def cover_letter(
    profile: Profile, criteria: SearchCriteria, job: Job, cv_content: dict[str, Any] | None
) -> tuple[CoverLetterDraft, str]:
    cv = f"\n\n<cv>\n{json.dumps(cv_content, ensure_ascii=False, indent=1)}\n</cv>" if cv_content else ""
    user = (
        f"<profil>\n{prompts.profile_block(profile, criteria)}\n</profil>{cv}\n\n"
        f"<offre>\n{prompts.job_block(job)}\n</offre>"
    )
    return structured(CoverLetterDraft, system=prompts.COVER_LETTER_SYSTEM, user=user, effort="high")


def outreach(
    profile: Profile, criteria: SearchCriteria, job: Job, contact: dict[str, Any] | None
) -> tuple[OutreachMessages, str]:
    recipient = (
        json.dumps(contact, ensure_ascii=False) if contact else "destinataire non identifié : formule neutre"
    )
    user = (
        f"<profil>\n{prompts.profile_block(profile, criteria)}\n</profil>\n\n"
        f"<offre>\n{prompts.job_block(job, max_chars=5000)}\n</offre>\n\n<destinataire>\n{recipient}\n</destinataire>"
    )
    return structured(OutreachMessages, system=prompts.OUTREACH_SYSTEM, user=user)

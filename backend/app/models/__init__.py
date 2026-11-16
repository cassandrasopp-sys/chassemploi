"""Point d'entrée unique des modèles (importé par Alembic pour l'autogénération)."""

from app.models.application import (
    APPLICATION_STATUSES,
    Application,
    ApplicationEvent,
    CoverLetter,
    CVDocument,
    CVVersion,
    RecruiterContact,
)
from app.models.job import Job, JobMatch
from app.models.system import (
    CoachConversation,
    CoachMessage,
    DataCache,
    Insight,
    Notification,
    SourceRun,
    TaskRun,
)
from app.models.user import Profile, SearchCriteria, User

__all__ = [
    "APPLICATION_STATUSES",
    "Application",
    "ApplicationEvent",
    "CVDocument",
    "CVVersion",
    "CoachConversation",
    "CoachMessage",
    "CoverLetter",
    "DataCache",
    "Insight",
    "Job",
    "JobMatch",
    "Notification",
    "Profile",
    "RecruiterContact",
    "SearchCriteria",
    "SourceRun",
    "TaskRun",
    "User",
]

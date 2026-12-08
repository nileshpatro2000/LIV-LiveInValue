import uuid
from dataclasses import dataclass

from app.models.user_profile import AppRole, UserProfile


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    user_id: uuid.UUID
    role: AppRole
    access_token: str
    profile: UserProfile

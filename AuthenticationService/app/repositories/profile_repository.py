import uuid
from datetime import datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user_profile import AccountStatus, AppRole, UserProfile


class ProfileRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, user_id: uuid.UUID) -> UserProfile | None:
        return await self.session.get(UserProfile, user_id)

    async def get_by_email(self, email: str) -> UserProfile | None:
        result = await self.session.execute(
            select(UserProfile).where(func.lower(UserProfile.email) == email.lower())
        )
        return result.scalar_one_or_none()

    async def upsert_auth_user(
        self,
        *,
        user_id: uuid.UUID,
        email: str,
        role: AppRole,
        full_name: str,
        phone: str | None,
        email_verified_at: datetime | None,
    ) -> UserProfile:
        profile = await self.get_by_id(user_id)
        if profile is None:
            profile = UserProfile(
                id=user_id,
                email=email,
                full_name=full_name,
                phone=phone,
                role=role,
                account_status=AccountStatus.ACTIVE,
                email_verified_at=email_verified_at,
            )
            self.session.add(profile)
        else:
            profile.email = email
            profile.role = role
            profile.email_verified_at = email_verified_at
            if full_name:
                profile.full_name = full_name
            if phone is not None:
                profile.phone = phone
        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def update_profile(
        self, user_id: uuid.UUID, values: dict[str, object]
    ) -> UserProfile | None:
        profile = await self.get_by_id(user_id)
        if profile is None:
            return None
        for field, value in values.items():
            setattr(profile, field, value)
        profile.updated_at = datetime.now(timezone.utc)
        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def set_account_status(
        self, user_id: uuid.UUID, status: AccountStatus
    ) -> UserProfile | None:
        profile = await self.get_by_id(user_id)
        if profile is None:
            return None
        profile.account_status = status
        profile.updated_at = datetime.now(timezone.utc)
        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def update_last_login(self, user_id: uuid.UUID) -> UserProfile | None:
        profile = await self.get_by_id(user_id)
        if profile is None:
            return None
        profile.last_login_at = datetime.now(timezone.utc)
        profile.updated_at = profile.last_login_at
        await self.session.commit()
        await self.session.refresh(profile)
        return profile

    async def list_profiles(
        self,
        *,
        role: AppRole | None,
        account_status: AccountStatus | None,
        query: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[UserProfile], int]:
        statement = select(UserProfile)
        count_statement = select(func.count()).select_from(UserProfile)
        filters = []
        if role is not None:
            filters.append(UserProfile.role == role)
        if account_status is not None:
            filters.append(UserProfile.account_status == account_status)
        if query:
            pattern = f"%{query.strip()}%"
            filters.append(
                or_(
                    UserProfile.email.ilike(pattern),
                    UserProfile.full_name.ilike(pattern),
                    UserProfile.phone.ilike(pattern),
                )
            )
        if filters:
            statement = statement.where(*filters)
            count_statement = count_statement.where(*filters)
        total = await self.session.scalar(count_statement)
        result = await self.session.execute(
            statement.order_by(UserProfile.created_at.desc()).offset(offset).limit(limit)
        )
        return list(result.scalars().all()), int(total or 0)

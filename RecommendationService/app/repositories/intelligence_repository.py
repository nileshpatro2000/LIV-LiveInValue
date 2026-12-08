import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.intelligence import (
    MatchingConfiguration,
    MatchingResult,
    MatchingRun,
    MatchingRunStatus,
    PreferenceAmenity,
    PreferenceLocation,
    PreferenceRoomType,
    UserPreference,
)
from app.ml.matching_engine import ScoredCandidate
from app.schemas.preferences import PreferenceWrite


class IntelligenceRepository:
    async def get_preference(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
    ) -> UserPreference | None:
        result = await session.execute(
            select(UserPreference)
            .options(
                selectinload(UserPreference.locations),
                selectinload(UserPreference.room_types),
                selectinload(UserPreference.amenities),
            )
            .where(UserPreference.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def upsert_preference(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        payload: PreferenceWrite,
    ) -> UserPreference:
        async with session.begin():
            preference = await self.get_preference(session, user_id)
            if preference is None:
                preference = UserPreference(user_id=user_id)
                session.add(preference)
            preference.city = payload.city
            preference.minimum_budget_paise = payload.minimum_budget_paise
            preference.maximum_budget_paise = payload.maximum_budget_paise
            preference.strict_budget = payload.strict_budget
            preference.available_from = payload.available_from
            preference.updated_at = datetime.now(timezone.utc)
            preference.locations = [
                PreferenceLocation(locality=locality, priority_order=index)
                for index, locality in enumerate(payload.preferred_locations)
            ]
            preference.room_types = [
                PreferenceRoomType(room_type=room_type) for room_type in payload.room_types
            ]
            preference.amenities = [
                PreferenceAmenity(amenity_id=amenity_id, is_required=True)
                for amenity_id in payload.required_amenity_ids
            ] + [
                PreferenceAmenity(amenity_id=amenity_id, is_required=False)
                for amenity_id in payload.optional_amenity_ids
            ]
            await session.flush()
        return preference

    async def get_active_configuration(self, session: AsyncSession) -> MatchingConfiguration | None:
        result = await session.execute(
            select(MatchingConfiguration).where(MatchingConfiguration.is_active.is_(True))
        )
        return result.scalar_one_or_none()

    async def create_run(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        configuration: MatchingConfiguration,
        filters_snapshot: dict[str, Any],
        status: MatchingRunStatus,
        scored_candidates: list[ScoredCandidate] | None = None,
    ) -> MatchingRun:
        run = MatchingRun(
            tenant_id=tenant_id,
            configuration_id=configuration.id,
            filters_snapshot=filters_snapshot,
            status=status,
            completed_at=datetime.now(timezone.utc),
        )
        session.add(run)
        await session.flush()
        for rank, scored in enumerate(scored_candidates or [], start=1):
            session.add(
                MatchingResult(
                    run_id=run.id,
                    property_id=scored.candidate.property_id,
                    room_id=scored.candidate.room_id,
                    total_score=scored.total_score,
                    component_scores=scored.component_scores,
                    explanations=scored.explanations,
                    rank=rank,
                )
            )
        await session.commit()
        await session.refresh(run)
        run.configuration = configuration
        return run

    async def get_run(
        self,
        session: AsyncSession,
        tenant_id: uuid.UUID,
        run_id: uuid.UUID,
    ) -> MatchingRun | None:
        result = await session.execute(
            select(MatchingRun)
            .options(selectinload(MatchingRun.configuration))
            .where(MatchingRun.id == run_id, MatchingRun.tenant_id == tenant_id)
        )
        return result.scalar_one_or_none()

    async def get_results(
        self,
        session: AsyncSession,
        run_id: uuid.UUID,
    ) -> list[MatchingResult]:
        result = await session.execute(
            select(MatchingResult).where(MatchingResult.run_id == run_id).order_by(MatchingResult.rank)
        )
        return list(result.scalars().all())

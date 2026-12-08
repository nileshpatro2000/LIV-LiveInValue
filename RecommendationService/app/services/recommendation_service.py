import logging
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError
from app.integrations.property_client import PropertyClient
from app.ml.matching_engine import (
    EffectivePreferences,
    ScoredCandidate,
    score_candidates,
    validate_weights,
)
from app.models.intelligence import MatchingRun, MatchingRunStatus, UserPreference
from app.repositories.intelligence_repository import IntelligenceRepository
from app.schemas.matching import MatchingRunCreate, PropertyCandidate
from app.schemas.preferences import PreferenceRead, PreferenceWrite

logger = logging.getLogger(__name__)


class RecommendationService:
    def __init__(
        self,
        settings: Settings,
        repository: IntelligenceRepository,
        property_client: PropertyClient,
    ) -> None:
        self.settings = settings
        self.repository = repository
        self.property_client = property_client

    async def get_preferences(self, session: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
        preference = await self.repository.get_preference(session, user_id)
        if preference is None:
            raise AppError("NOT_FOUND", "Preferences have not been configured.", 404)
        return self._preference_read(preference).model_dump(mode="json")

    async def put_preferences(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        payload: PreferenceWrite,
        request_id: str,
    ) -> dict[str, Any]:
        amenity_ids = set(payload.required_amenity_ids) | set(payload.optional_amenity_ids)
        if amenity_ids:
            valid_ids = await self.property_client.list_active_amenity_ids(request_id)
            unknown_ids = sorted(str(item) for item in amenity_ids - valid_ids)
            if unknown_ids:
                raise AppError(
                    "VALIDATION_ERROR",
                    "One or more amenity IDs are not active.",
                    422,
                    {"unknown_amenity_ids": unknown_ids},
                )
        preference = await self.repository.upsert_preference(session, user_id, payload)
        return self._preference_read(preference).model_dump(mode="json")

    async def create_matching_run(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        payload: MatchingRunCreate,
        request_id: str,
    ) -> dict[str, Any]:
        preference = await self.repository.get_preference(session, user_id)
        configuration = await self.repository.get_active_configuration(session)
        if configuration is None:
            raise AppError("DEPENDENCY_UNAVAILABLE", "Matching configuration is unavailable.", 503)
        try:
            weights = validate_weights(configuration.weights)
        except ValueError as exc:
            logger.error("Active matching configuration is invalid")
            raise AppError("DEPENDENCY_UNAVAILABLE", "Matching configuration is invalid.", 503) from exc
        effective = self._effective_preferences(preference, payload)
        if preference is None and not self._has_explicit_filters(payload):
            raise AppError(
                "PREFERENCES_REQUIRED",
                "Save preferences or provide explicit matching filters.",
                422,
            )
        if effective.city is None and not self._has_explicit_filters(payload):
            raise AppError(
                "PREFERENCES_REQUIRED",
                "A city or other explicit matching filter is required.",
                422,
            )
        if set(effective.required_amenity_ids).intersection(effective.optional_amenity_ids):
            raise AppError(
                "VALIDATION_ERROR",
                "An amenity cannot be both required and optional.",
                422,
            )
        await session.commit()
        filters_snapshot = self._filters_snapshot(effective)
        search_filters = self._property_search_filters(effective)
        try:
            candidates = await self.property_client.search_candidates(
                search_filters,
                self.settings.max_candidates,
                request_id,
            )
        except AppError as exc:
            failed_run = await self.repository.create_run(
                session,
                user_id,
                configuration,
                filters_snapshot,
                MatchingRunStatus.FAILED,
            )
            exc.details["run_id"] = str(failed_run.id)
            raise
        eligible = [
            item
            for item in candidates
            if item.available_beds > 0 and (effective.city is None or item.city.casefold() == effective.city.casefold())
        ]
        scored = score_candidates(eligible, effective, weights)[: payload.limit]
        summaries = [self._candidate_summary(item.candidate) for item in scored]
        persisted_snapshot = {**filters_snapshot, "candidate_summaries": summaries}
        run = await self.repository.create_run(
            session,
            user_id,
            configuration,
            persisted_snapshot,
            MatchingRunStatus.COMPLETED,
            scored,
        )
        return self._run_response(run, scored)

    async def get_matching_run(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        run_id: uuid.UUID,
    ) -> dict[str, Any]:
        run = await self._owned_run(session, user_id, run_id)
        return self._run_summary(run)

    async def get_matching_results(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        run_id: uuid.UUID,
    ) -> dict[str, Any]:
        run = await self._owned_run(session, user_id, run_id)
        rows = await self.repository.get_results(session, run.id)
        summaries = {
            str(item["room_id"]): item
            for item in run.filters_snapshot.get("candidate_summaries", [])
            if isinstance(item, dict) and item.get("room_id")
        }
        results = []
        for row in rows:
            summary = summaries.get(str(row.room_id))
            if summary is None:
                raise AppError(
                    "DEPENDENCY_UNAVAILABLE",
                    "A saved matching result is missing its listing snapshot.",
                    503,
                )
            results.append(
                {
                    **summary,
                    "rank": row.rank,
                    "total_score": float(row.total_score),
                    "component_scores": row.component_scores,
                    "explanations": row.explanations,
                }
            )
        return {
            "run_id": str(run.id),
            "configuration_version": run.configuration.version,
            "status": run.status.value,
            "results": results,
        }

    async def _owned_run(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        run_id: uuid.UUID,
    ) -> MatchingRun:
        run = await self.repository.get_run(session, user_id, run_id)
        if run is None:
            raise AppError("NOT_FOUND", "Matching run was not found.", 404)
        return run

    def _effective_preferences(
        self,
        preference: UserPreference | None,
        payload: MatchingRunCreate,
    ) -> EffectivePreferences:
        override = payload.filters_override
        pref_locations = tuple(item.locality for item in preference.locations) if preference else ()
        pref_room_types = tuple(item.room_type for item in preference.room_types) if preference else ()
        pref_required = frozenset(
            str(item.amenity_id)
            for item in (preference.amenities if preference else [])
            if item.is_required
        )
        pref_optional = frozenset(
            str(item.amenity_id)
            for item in (preference.amenities if preference else [])
            if not item.is_required
        )
        required = (
            frozenset(str(item) for item in override.required_amenity_ids)
            if override and override.required_amenity_ids is not None
            else pref_required
        )
        optional = (
            frozenset(str(item) for item in override.optional_amenity_ids)
            if override and override.optional_amenity_ids is not None
            else pref_optional
        )
        return EffectivePreferences(
            city=(override.city if override and override.city is not None else preference.city if preference else None),
            minimum_budget_paise=(
                override.minimum_budget_paise
                if override and override.minimum_budget_paise is not None
                else preference.minimum_budget_paise if preference else None
            ),
            maximum_budget_paise=(
                override.maximum_budget_paise
                if override and override.maximum_budget_paise is not None
                else preference.maximum_budget_paise if preference else None
            ),
            strict_budget=(
                override.strict_budget
                if override and override.strict_budget is not None
                else preference.strict_budget if preference else False
            ),
            preferred_locations=(
                tuple(override.preferred_locations)
                if override and override.preferred_locations is not None
                else pref_locations
            ),
            room_types=(
                tuple(override.room_types)
                if override and override.room_types is not None
                else pref_room_types
            ),
            required_amenity_ids=required,
            optional_amenity_ids=optional,
            available_from=(
                override.available_from
                if override and override.available_from is not None
                else preference.available_from if preference else None
            ),
            property_types=tuple(override.property_types) if override else (),
            freshness=tuple(override.freshness) if override else (),
        )

    @staticmethod
    def _has_explicit_filters(payload: MatchingRunCreate) -> bool:
        override = payload.filters_override
        if override is None:
            return False
        return bool(
            override.city
            or override.minimum_budget_paise is not None
            or override.maximum_budget_paise is not None
            or override.preferred_locations
            or override.room_types
            or override.required_amenity_ids
            or override.optional_amenity_ids
            or override.available_from
            or override.property_types
            or override.freshness
        )

    @staticmethod
    def _property_search_filters(preferences: EffectivePreferences) -> dict[str, Any]:
        filters: dict[str, Any] = {"city": preferences.city}
        if preferences.preferred_locations:
            filters["localities"] = list(preferences.preferred_locations)
        if preferences.room_types:
            filters["room_types"] = list(preferences.room_types)
        if preferences.available_from is not None:
            filters["available_from"] = preferences.available_from
        if preferences.strict_budget:
            filters["min_rent_paise"] = preferences.minimum_budget_paise
            filters["max_rent_paise"] = preferences.maximum_budget_paise
        selected_amenity_ids = preferences.required_amenity_ids | preferences.optional_amenity_ids
        if selected_amenity_ids:
            filters["amenity_ids"] = sorted(selected_amenity_ids)
        if preferences.property_types:
            filters["property_types"] = list(preferences.property_types)
        if preferences.freshness:
            filters["freshness"] = list(preferences.freshness)
        return filters

    @staticmethod
    def _filters_snapshot(preferences: EffectivePreferences) -> dict[str, Any]:
        return {
            "city": preferences.city,
            "minimum_budget_paise": preferences.minimum_budget_paise,
            "maximum_budget_paise": preferences.maximum_budget_paise,
            "strict_budget": preferences.strict_budget,
            "preferred_locations": list(preferences.preferred_locations),
            "room_types": [item.value for item in preferences.room_types],
            "required_amenity_ids": sorted(preferences.required_amenity_ids),
            "optional_amenity_ids": sorted(preferences.optional_amenity_ids),
            "available_from": preferences.available_from.isoformat() if preferences.available_from else None,
            "property_types": list(preferences.property_types),
            "freshness": list(preferences.freshness),
        }

    @staticmethod
    def _candidate_summary(candidate: PropertyCandidate) -> dict[str, Any]:
        return candidate.model_dump(mode="json")

    def _run_response(self, run: MatchingRun, scored: list[ScoredCandidate]) -> dict[str, Any]:
        summaries = {str(item.candidate.room_id): self._candidate_summary(item.candidate) for item in scored}
        results = []
        for rank, item in enumerate(scored, start=1):
            results.append(
                {
                    **summaries[str(item.candidate.room_id)],
                    "rank": rank,
                    "total_score": item.total_score,
                    "component_scores": item.component_scores,
                    "explanations": item.explanations,
                }
            )
        return {
            "run_id": str(run.id),
            "configuration_version": run.configuration.version,
            "status": run.status.value,
            "created_at": run.created_at.isoformat(),
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "results": results,
        }

    @staticmethod
    def _run_summary(run: MatchingRun) -> dict[str, Any]:
        snapshot = {
            key: value
            for key, value in run.filters_snapshot.items()
            if key != "candidate_summaries"
        }
        return {
            "run_id": str(run.id),
            "configuration_version": run.configuration.version,
            "status": run.status.value,
            "created_at": run.created_at.isoformat(),
            "completed_at": run.completed_at.isoformat() if run.completed_at else None,
            "filters_snapshot": snapshot,
        }

    @staticmethod
    def _preference_read(preference: UserPreference) -> PreferenceRead:
        return PreferenceRead(
            id=preference.id,
            city=preference.city,
            minimum_budget_paise=preference.minimum_budget_paise,
            maximum_budget_paise=preference.maximum_budget_paise,
            strict_budget=preference.strict_budget,
            preferred_locations=[item.locality for item in preference.locations],
            room_types=[item.room_type for item in preference.room_types],
            required_amenity_ids=sorted(
                (item.amenity_id for item in preference.amenities if item.is_required),
                key=str,
            ),
            optional_amenity_ids=sorted(
                (item.amenity_id for item in preference.amenities if not item.is_required),
                key=str,
            ),
            available_from=preference.available_from,
            created_at=preference.created_at,
            updated_at=preference.updated_at,
        )

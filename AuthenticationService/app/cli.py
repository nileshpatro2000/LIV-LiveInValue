import argparse
import asyncio
import logging
import sys

import httpx
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.errors import AppError, SupabaseAuthError, SupabaseUnavailable
from app.core.logging import configure_logging
from app.db.session import create_session_factory
from app.integrations.supabase_auth import SupabaseAuthClient
from app.repositories.profile_repository import ProfileRepository
from app.services.auth_service import AuthService
from app.services.profile_service import ProfileService

logger = logging.getLogger(__name__)


async def find_auth_user_by_email(
    client: SupabaseAuthClient, email: str
) -> dict[str, object] | None:
    page = 1
    while True:
        users = await client.list_users(page=page)
        if not users:
            return None
        match = next(
            (
                user
                for user in users
                if isinstance(user.get("email"), str)
                and user["email"].lower() == email.lower()
            ),
            None,
        )
        if match:
            return match
        if len(users) < 100:
            return None
        page += 1


async def promote_admin(email: str) -> int:
    settings = get_settings()
    timeout = httpx.Timeout(settings.supabase_timeout_seconds)
    http_client = httpx.AsyncClient(timeout=timeout)
    engine, session_factory = create_session_factory(settings)
    try:
        supabase = SupabaseAuthClient(settings, http_client)
        auth_user = await find_auth_user_by_email(supabase, email)
        if auth_user is None:
            print("No Supabase Auth user exists for that email.")
            return 1
        if not (auth_user.get("email_confirmed_at") or auth_user.get("confirmed_at")):
            print("The account must confirm its email before ADMIN promotion.")
            return 1
        answer = input(
            f"Promote the existing confirmed account to ADMIN? Type 'yes' to continue: "
        )
        if answer.strip().lower() != "yes":
            print("Promotion cancelled.")
            return 1
        async with session_factory() as session:
            profiles = ProfileService(ProfileRepository(session))
            service = AuthService(
                supabase,
                profiles,
                email_confirmation_required=settings.auth_email_confirmation_required,
            )
            profile = await service.promote_admin(auth_user)
        logger.info(
            "Operator promoted an account",
            extra={
                "action": "admin_promotion",
                "target_id": str(profile.id),
                "outcome": "success",
            },
        )
        print("ADMIN role set and profile mirror synchronized.")
        return 0
    finally:
        await http_client.aclose()
        await engine.dispose()


def main() -> None:
    configure_logging(get_settings().log_level)
    parser = argparse.ArgumentParser(prog="liv-auth")
    commands = parser.add_subparsers(dest="command", required=True)
    promote = commands.add_parser("promote-admin")
    promote.add_argument("--email", required=True)
    args = parser.parse_args()
    try:
        exit_code = asyncio.run(promote_admin(args.email))
    except (AppError, SupabaseAuthError, SupabaseUnavailable, SQLAlchemyError) as exc:
        logger.error(
            "ADMIN promotion command failed",
            extra={"action": "admin_promotion", "outcome": type(exc).__name__},
        )
        exit_code = 1
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.db.models import IdentityProvider, UserIdentity


class IdentityRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def find(self, provider: IdentityProvider, subject: str) -> UserIdentity | None:
        return await self._session.scalar(
            select(UserIdentity).where(
                UserIdentity.provider == provider, UserIdentity.subject == subject
            )
        )

    async def add(
        self,
        *,
        user_id: uuid.UUID,
        provider: IdentityProvider,
        subject: str,
        email: str,
        last_login_at: datetime,
    ) -> UserIdentity:
        """Raises `IntegrityError` when the provider account is already linked to a user."""
        identity = UserIdentity(
            user_id=user_id,
            provider=provider,
            subject=subject,
            email=email,
            last_login_at=last_login_at,
        )
        self._session.add(identity)
        await self._session.flush()
        return identity

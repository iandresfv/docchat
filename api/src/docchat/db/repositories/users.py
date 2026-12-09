import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from docchat.db.models import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self, *, email: str, password_hash: str | None, email_verified: bool = False
    ) -> User:
        """Raises `IntegrityError` when the email is taken (in any case)."""
        user = User(email=email, password_hash=password_hash, email_verified=email_verified)
        self._session.add(user)
        await self._session.flush()  # sends the INSERT now, so a duplicate fails here
        return user

    async def get(self, user_id: uuid.UUID) -> User | None:
        return await self._session.get(User, user_id)

    async def by_email(self, email: str) -> User | None:
        # citext makes this comparison case-insensitive.
        return await self._session.scalar(select(User).where(User.email == email))

    async def delete(self, user: User) -> None:
        await self._session.delete(user)
        await self._session.flush()

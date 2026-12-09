"""Deleting an account and everything it holds."""

import uuid

import structlog
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from docchat.db.repositories.pdfs import PdfRepository
from docchat.db.repositories.users import UserRepository
from docchat.ports.object_storage import ObjectStorage
from docchat.ports.vector_index import VectorIndex

logger = structlog.get_logger("docchat.accounts")


class AccountService:
    def __init__(
        self,
        *,
        session: AsyncSession,
        users: UserRepository,
        pdfs: PdfRepository,
        storage: ObjectStorage,
        index: VectorIndex,
    ) -> None:
        self._session = session
        self._users = users
        self._pdfs = pdfs
        self._storage = storage
        self._index = index

    async def delete(self, user_id: uuid.UUID) -> None:
        """Each PDF's vectors and stored file, then the account's row: its identities, sessions,
        PDFs, conversations, messages and scores go with it (ON DELETE CASCADE). In that order,
        a failure halfway leaves the account in place, and deleting it again finishes the job.

        The usage ledger keeps its rows without the user, so a deleted account's spend still
        counts towards the deployment's monthly cap. Deleting an account twice is not an error.
        """
        user = await self._users.get(user_id)
        if user is None:
            return
        pdfs = await self._pdfs.all_owned(user_id)
        for pdf in pdfs:
            await run_in_threadpool(self._index.delete_pdf, pdf.id)
            await run_in_threadpool(self._storage.delete, pdf.storage_key)
        await self._users.delete(user)
        await self._session.commit()
        logger.info("account.deleted", user_id=str(user_id), pdfs=len(pdfs))

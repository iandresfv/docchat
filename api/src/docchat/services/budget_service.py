"""Limits on asking, and what a user has spent."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from docchat.core.errors import BudgetExceeded, Conflict, ErrorCode, RateLimited
from docchat.core.rate_limit import RateLimiter
from docchat.core.settings import Settings
from docchat.db.repositories.usage import UsageRepository, UsageTotals
from docchat.observability.metrics import BUDGET_REJECTIONS_TOTAL


@dataclass(frozen=True, slots=True)
class UsageReport:
    today: UsageTotals
    month: UsageTotals
    daily_token_limit: int


class BudgetService:
    def __init__(self, *, limiter: RateLimiter, usage: UsageRepository, settings: Settings) -> None:
        self._limiter = limiter
        self._usage = usage
        self._settings = settings

    async def admit_question(
        self, user_id: uuid.UUID, *, messages_so_far: int, now: datetime | None = None
    ) -> None:
        """Raises `Conflict` when the conversation is full, `RateLimited` past the per-minute
        limit, and `BudgetExceeded` past the user's daily tokens or everyone's monthly USD.
        Cheapest first: a full conversation spends no Redis call, a throttled one no query.

        Checked before the answer, so the answer that crosses a budget is still given: a budget
        bounds the spend to one answer past it, not to the token. Both budgets are read from
        the usage ledger, which deleting a conversation does not shorten.
        """
        settings = self._settings
        limit = settings.max_messages_per_conversation
        if messages_so_far + 2 > limit:
            BUDGET_REJECTIONS_TOTAL.labels("conversation").inc()
            raise Conflict(
                f"This conversation has reached its {limit} messages: start a new one.",
                code=ErrorCode.CONVERSATION_FULL,
                params={"limit": limit},
            )
        try:
            await self._limiter.hit(
                f"messages:{user_id}",
                limit=settings.rate_limit_messages_per_min,
                window_seconds=60,
                code=ErrorCode.TOO_MANY_MESSAGES,
            )
        except RateLimited:
            BUDGET_REJECTIONS_TOTAL.labels("messages").inc()
            raise
        now = now or datetime.now(UTC)
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        today = await self._usage.usage_since(user_id, day)
        if today.tokens >= settings.user_daily_token_budget:
            BUDGET_REJECTIONS_TOTAL.labels("daily_tokens").inc()
            tomorrow = day + timedelta(days=1)
            raise BudgetExceeded(
                f"You have used today's {settings.user_daily_token_budget} tokens: "
                "come back after midnight UTC.",
                retry_after=int((tomorrow - now).total_seconds()) + 1,
                code=ErrorCode.DAILY_TOKENS_SPENT,
                params={"limit": settings.user_daily_token_budget},
            )
        cap = settings.global_monthly_usd_cap
        if cap and await self._usage.cost_since(day.replace(day=1)) >= cap:
            BUDGET_REJECTIONS_TOTAL.labels("monthly_usd").inc()
            raise BudgetExceeded(
                "This deployment has spent its monthly model budget: questions resume next month.",
                code=ErrorCode.MONTHLY_BUDGET_SPENT,
            )

    async def usage(self, user_id: uuid.UUID, *, now: datetime | None = None) -> UsageReport:
        """Today and this month, in UTC."""
        now = now or datetime.now(UTC)
        day = now.replace(hour=0, minute=0, second=0, microsecond=0)
        return UsageReport(
            today=await self._usage.usage_since(user_id, day),
            month=await self._usage.usage_since(user_id, day.replace(day=1)),
            daily_token_limit=self._settings.user_daily_token_budget,
        )

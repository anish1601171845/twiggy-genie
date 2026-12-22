"""Budget guardrail: validates the FINAL payable total (items + delivery + platform + tax)."""
from __future__ import annotations

from app.errors import CommerceError
from app.utils.money import fmt_inr


def effective_budget(profile_default: int | None, session_budget: int | None) -> int | None:
    """A request/session budget overrides the profile default.

    The session budget is set only from an explicit user statement; it may be higher than
    the default (an explicit revision) or lower (a stricter request).
    """
    if session_budget is not None:
        return session_budget
    return profile_default


def check_total(total_paise: int, budget_paise: int | None) -> None:
    if budget_paise is not None and total_paise > budget_paise:
        raise CommerceError(
            "BUDGET_EXCEEDED",
            f"Total {fmt_inr(total_paise)} exceeds your budget of {fmt_inr(budget_paise)}.",
            {"total_paise": total_paise, "budget_paise": budget_paise, "over_by_paise": total_paise - budget_paise},
        )

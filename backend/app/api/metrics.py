"""Observability for the dashboard: saved evaluation reports and the caller's own tool-call trace."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.dependencies import current_user, db_session
from app.models import ToolCallLog
from app.services.context import UserContext

router = APIRouter(prefix="/api", tags=["metrics"])


def _results_dir() -> Path:
    p = Path(get_settings().evals_results_dir)
    return p if p.is_absolute() else (Path(__file__).resolve().parents[2] / p).resolve()


@router.get("/eval/results")
async def eval_results() -> dict:
    """Real saved evaluation reports (no user data)."""
    d = _results_dir()
    files = sorted(d.glob("*.json"), reverse=True) if d.exists() else []
    reports = []
    for f in files[:20]:
        try:
            j = json.loads(f.read_text())
            reports.append({"file": f.name, "summary": j.get("summary"), "metadata": j.get("metadata"),
                            "cases": j.get("cases", [])[:200]})
        except (OSError, ValueError):
            continue
    return {"reports": reports}


@router.get("/metrics/tools")
async def my_tool_metrics(ctx: UserContext = Depends(current_user), db: AsyncSession = Depends(db_session)) -> dict:
    rows = (await db.execute(
        select(ToolCallLog.tool_name, func.count(), func.avg(ToolCallLog.duration_ms),
               func.sum(case((ToolCallLog.status == "error", 1), else_=0)))
        .where(ToolCallLog.user_id == ctx.user_id).group_by(ToolCallLog.tool_name))).all()
    recent = (await db.execute(select(ToolCallLog).where(ToolCallLog.user_id == ctx.user_id)
                               .order_by(ToolCallLog.id.desc()).limit(30))).scalars().all()
    return {"tools": [{"tool": r[0], "calls": r[1], "avg_ms": round(float(r[2] or 0), 1), "errors": int(r[3] or 0)}
                      for r in rows],
            "recent": [{"tool": t.tool_name, "status": t.status, "error_code": t.error_code, "ms": t.duration_ms,
                        "args": t.arguments, "at": t.created_at.isoformat()} for t in recent]}

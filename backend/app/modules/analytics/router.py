"""Policymaker Aggregate Statistics API endpoints (F-14)."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import ActorContext, require_roles
from app.modules.analytics.schemas import PolicymakerAnalyticsSummary
from app.modules.analytics.service import compute_policymaker_summary

analytics_router = APIRouter(prefix="/analytics", tags=["policymaker-analytics"])

AnalyticsPeriod = Literal["all", "30d", "90d", "1y"]


@analytics_router.get("/summary", response_model=PolicymakerAnalyticsSummary)
async def get_policymaker_summary(
    _: Annotated[ActorContext, Depends(require_roles("policymaker", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    period: Annotated[AnalyticsPeriod, Query()] = "all",
) -> PolicymakerAnalyticsSummary:
    """Return threshold-suppressed aggregate statistics for policy audiences (FR-140 to FR-143)."""
    return await compute_policymaker_summary(db, period=period)

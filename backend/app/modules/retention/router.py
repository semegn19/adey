"""Admin router for triggering/auditing data retention sweeps (NFR-014)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import StorageAdapter, get_storage_adapter
from app.core.database import get_db
from app.core.dependencies import ActorContext, require_roles
from app.modules.retention.schemas import RetentionSweepResponse
from app.modules.retention.service import run_retention_sweep

retention_router = APIRouter(prefix="/admin/retention", tags=["admin-retention"])


@retention_router.post(
    "/sweep",
    response_model=RetentionSweepResponse,
    summary="Run automated data retention & hard-deletion sweep (admin only)",
)
async def trigger_retention_sweep(
    actor: Annotated[ActorContext, Depends(require_roles("admin", "platform_admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    storage: Annotated[StorageAdapter, Depends(get_storage_adapter)],
) -> RetentionSweepResponse:
    """Execute an immediate retention & hard-deletion sweep and return purged counts."""
    _ = actor
    return await run_retention_sweep(db, storage)

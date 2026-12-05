"""CLI & background worker for automated data retention sweeps (NFR-014)."""

import argparse
import asyncio
import logging

from app.adapters.storage import get_storage_adapter
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.modules.retention.schemas import RetentionSweepResponse
from app.modules.retention.service import run_retention_sweep

logger = logging.getLogger(__name__)


async def run_once() -> RetentionSweepResponse:
    """Execute a single retention sweep using a fresh DB session and configured storage."""
    storage = get_storage_adapter()
    async with AsyncSessionLocal() as db:
        return await run_retention_sweep(db, storage)


async def retention_worker_loop(interval_seconds: int | None = None) -> None:
    """Run retention sweeps periodically until cancelled."""
    settings = get_settings()
    interval = interval_seconds or settings.RETENTION_SWEEP_INTERVAL_SECONDS
    while True:
        try:
            summary = await run_once()
            logger.info("Retention sweep finished: %s", summary.model_dump())
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Retention worker sweep failed.")
        await asyncio.sleep(interval)


def main() -> None:
    parser = argparse.ArgumentParser(description="BRUH-Enat data retention & hard-deletion worker")
    parser.add_argument("--once", action="store_true", help="Run a single sweep and exit.")
    args = parser.parse_args()

    if args.once:
        summary = asyncio.run(run_once())
        print(summary.model_dump_json(indent=2))
    else:
        asyncio.run(retention_worker_loop())


if __name__ == "__main__":
    main()

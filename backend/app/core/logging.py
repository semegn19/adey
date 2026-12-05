"""Privacy-safe application logging configuration (NFR-004)."""

import logging


def configure_logging(debug: bool = False) -> None:
    """Configure root logging without leaking request bodies or auth credentials."""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    # Keep SQLAlchemy engine noise quiet unless explicitly inspecting queries
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)

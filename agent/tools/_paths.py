"""Back-compat shim; new code should import from `agent.paths`."""
from agent.paths import (
    CATALOG_DIR,
    CUSTOMERS_DIR,
    FIXTURES,
    POLICIES_DIR,
    PROJECT_ROOT,
    TICKETS_DIR,
)

__all__ = [
    "CATALOG_DIR",
    "CUSTOMERS_DIR",
    "FIXTURES",
    "POLICIES_DIR",
    "PROJECT_ROOT",
    "TICKETS_DIR",
]

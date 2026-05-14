"""Shared filesystem paths. Kept dependency-free to avoid import cycles."""
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = PROJECT_ROOT / "fixtures"
TICKETS_DIR = FIXTURES / "tickets"
CUSTOMERS_DIR = FIXTURES / "customers"
CATALOG_DIR = FIXTURES / "catalog"
POLICIES_DIR = FIXTURES / "policies"

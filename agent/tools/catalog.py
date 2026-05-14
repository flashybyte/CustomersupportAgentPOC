import json

from agent.schema import CatalogItem
from agent.tools._paths import CATALOG_DIR


class SkuNotFoundError(LookupError):
    pass


def search_catalog(sku: str) -> CatalogItem:
    path = CATALOG_DIR / f"{sku}.json"
    if not path.exists():
        raise SkuNotFoundError(f"sku {sku!r} not found")
    return CatalogItem.model_validate(json.loads(path.read_text()))

import json

from agent.schema import CustomerRecord
from agent.tools._paths import CUSTOMERS_DIR


class CustomerNotFoundError(LookupError):
    pass


def lookup_customer(customer_id: str) -> CustomerRecord:
    path = CUSTOMERS_DIR / f"{customer_id}.json"
    if not path.exists():
        raise CustomerNotFoundError(f"customer {customer_id!r} not found")
    return CustomerRecord.model_validate(json.loads(path.read_text()))

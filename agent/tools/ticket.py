import json

from agent.schema import TicketRecord
from agent.tools._paths import TICKETS_DIR


class TicketNotFoundError(LookupError):
    pass


def get_ticket(ticket_id: str) -> TicketRecord:
    path = TICKETS_DIR / f"{ticket_id}.json"
    if not path.exists():
        raise TicketNotFoundError(f"ticket {ticket_id!r} not found")
    return TicketRecord.model_validate(json.loads(path.read_text()))

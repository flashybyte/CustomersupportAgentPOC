import pytest

from agent.tools import get_ticket, lookup_customer, search_catalog, search_policies
from agent.tools.catalog import SkuNotFoundError
from agent.tools.crm import CustomerNotFoundError
from agent.tools.ticket import TicketNotFoundError


def test_get_ticket_loads_record():
    ticket = get_ticket("T-1001")
    assert ticket.ticket_id == "T-1001"
    assert ticket.customer_id == "C-502"
    assert ticket.thread, "thread should be non-empty"


def test_get_ticket_raises_on_unknown():
    with pytest.raises(TicketNotFoundError):
        get_ticket("T-9999")


def test_lookup_customer_returns_record():
    customer = lookup_customer("C-503")
    assert customer.tier == "vip"
    assert customer.lifetime_value_usd > 5000


def test_lookup_customer_raises_on_unknown():
    with pytest.raises(CustomerNotFoundError):
        lookup_customer("C-0000")


def test_search_catalog_returns_item():
    item = search_catalog("SKU-9004")
    assert item.regulated is True
    assert item.return_window_days == 14


def test_search_catalog_raises_on_unknown():
    with pytest.raises(SkuNotFoundError):
        search_catalog("SKU-9999")


def test_search_policies_finds_refund_chunk():
    chunks = search_policies("refund late delivery", top_k=3)
    assert chunks, "expected at least one policy chunk for late-delivery refund query"
    assert any("refunds" in c.policy_id for c in chunks)


def test_search_policies_finds_fraud_chunk():
    chunks = search_policies("new account chargeback fraud", top_k=3)
    assert any("fraud" in c.policy_id for c in chunks)


def test_search_policies_finds_vip_chunk():
    chunks = search_policies("vip courtesy credit", top_k=3)
    assert any("vip" in c.policy_id for c in chunks)


def test_search_policies_finds_regulated_chunk():
    chunks = search_policies("lithium hazmat battery", top_k=3)
    assert any("regulated" in c.policy_id for c in chunks)


def test_search_policies_empty_query_returns_empty():
    assert search_policies("", top_k=3) == []


def test_all_ten_ticket_fixtures_load():
    for i in range(1, 11):
        ticket = get_ticket(f"T-100{i}" if i < 10 else f"T-10{i}")
        assert ticket.ticket_id.startswith("T-")

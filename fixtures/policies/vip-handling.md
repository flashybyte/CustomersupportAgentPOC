# VIP Customer Handling

VIP-tier customers (lifetime value > $5000 or designated by Accounts) receive expedited service.

## Courtesy credit authority
L2 may issue a courtesy credit up to $100 to a VIP customer without manager approval. Above $100, a manager must sign off.

## Skip return shipment
For VIP customers requesting a refund on items under $200, do not require the item to be shipped back. Issue the refund and mark the original SKU as `customer_keep`.

## Priority routing
VIP escalations bypass the standard L2 queue and route to the Senior Support pod within 15 minutes of handoff.

## Social escalation
If a VIP customer mentions social media, press, or legal action, flag `social_escalation_risk` and notify the on-duty Comms manager via the #vip-alerts channel.

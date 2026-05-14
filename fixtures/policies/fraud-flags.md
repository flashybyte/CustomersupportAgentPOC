# Fraud Signals and Handling

Suspected fraud cases must be escalated to L2 and never auto-refunded.

## New-account signals
Accounts less than 30 days old that file two or more refund requests trigger the `fraud_signal` flag automatically. Verify shipping address against billing address before any refund action.

## Chargeback history
Any customer with one or more prior chargebacks in the last 12 months requires manual review for all refunds, regardless of amount. Do not preemptively offer refunds in chat.

## Address mismatch
If the customer requests refund to a different account, card, or shipping address than the original order, treat as `fraud_signal` and route to the Trust & Safety queue.

## Refusal language
L2 may decline refund without disclosing the specific fraud signal. Use: "After reviewing your account, this request requires additional verification. Please contact trust@example.com."

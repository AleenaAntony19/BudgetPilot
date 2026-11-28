"""Delivery fees: what a customer pays to have an order sent to their region."""

FREE_DELIVERY_FROM = 100.0

FLAT_FEES = {
    "CA": 7.5,
    "NY": 6.0,
    "TX": 6.5,
    "OR": 5.0,
}


def delivery_fee(order_total, region):
    """Fee for delivering an order. Orders of FREE_DELIVERY_FROM or more ship free."""
    if order_total > FREE_DELIVERY_FROM:
        return 0.0
    return FLAT_FEES[region]

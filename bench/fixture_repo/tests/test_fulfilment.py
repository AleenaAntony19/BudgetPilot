import pytest

from shop.fulfilment import delivery_fee


def test_small_order_pays_the_flat_fee():
    assert delivery_fee(40.0, "CA") == 7.5


def test_large_order_ships_free():
    assert delivery_fee(250.0, "NY") == 0.0


def test_unknown_region_is_an_error():
    with pytest.raises(KeyError):
        delivery_fee(10.0, "ZZ")

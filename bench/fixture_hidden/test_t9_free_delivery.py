from shop.fulfilment import delivery_fee


def test_exactly_the_threshold_ships_free():
    assert delivery_fee(100.0, "CA") == 0.0


def test_just_under_the_threshold_still_pays():
    assert delivery_fee(99.99, "CA") == 7.5


def test_over_the_threshold_ships_free():
    assert delivery_fee(100.01, "NY") == 0.0

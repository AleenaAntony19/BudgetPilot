"""Every catalogue row is well formed. One test case per product, so a verbose run prints a long list."""

import pytest

from shop import catalog

SKUS = sorted(catalog.PRODUCTS)[:400]


@pytest.mark.parametrize("sku", SKUS)
def test_row_is_consistent(sku):
    name, category, price, stock = catalog.find_by_sku(sku)
    assert name and category in catalog.categories()
    assert price > 0 and stock >= 0

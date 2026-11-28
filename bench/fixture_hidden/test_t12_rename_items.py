import pathlib
import re

import shop.cart
from shop import report
from shop.cart import Cart
from shop.orders import place_order


def test_new_attribute_exists_and_old_one_is_gone():
    cart = Cart()
    cart.add("GAR-0001", 2)
    assert cart.lines == {"GAR-0001": 2}
    assert not hasattr(cart, "items")


def test_no_reference_to_the_old_attribute_remains():
    root = pathlib.Path(shop.cart.__file__).resolve().parent.parent
    pattern = re.compile(r"\b(self|cart)\.items\b")
    offenders = [str(p.relative_to(root)) for p in list(root.glob("shop/*.py")) + list(root.glob("tests/*.py"))
                 if pattern.search(p.read_text())]
    assert offenders == []


def test_callers_still_work():
    cart = Cart()
    cart.add("GAR-0001")
    assert cart.describe() == "1 line(s), 91.61 USD"
    assert report.category_totals(cart) == {"office": "91.61 USD"}
    assert "GAR-0001 x1" in place_order(cart).receipt()

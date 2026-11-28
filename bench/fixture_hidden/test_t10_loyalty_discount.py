from shop import report
from shop.cart import Cart
from shop.orders import place_order


def loyal_cart():
    cart = Cart(region="CA", loyalty=True)
    cart.add("GAR-0001")
    return cart


def plain_cart():
    cart = Cart(region="CA")
    cart.add("GAR-0001")
    return cart


def test_discount_is_five_percent_of_the_subtotal():
    cart = loyal_cart()
    assert cart.loyalty_discount() == 4.58
    assert cart.subtotal() == 91.61
    assert plain_cart().loyalty_discount() == 0.0


def test_tax_is_charged_on_the_discounted_subtotal():
    assert loyal_cart().total_with_tax() == 93.34
    assert plain_cart().total_with_tax() == round(91.61 + round(91.61 * 0.0725, 2), 2)


def test_describe_mentions_the_discount_only_for_loyal_carts():
    assert loyal_cart().describe() == "1 line(s), 91.61 USD, loyalty -4.58 USD"
    assert plain_cart().describe() == "1 line(s), 91.61 USD"


def test_summary_line_shows_the_discounted_subtotal():
    assert report.summary_line(loyal_cart()) == "Cart: 87.03 USD before tax (loyalty -4.58 USD)"
    assert report.summary_line(plain_cart()) == "Cart: 91.61 USD before tax"


def test_receipt_has_a_loyalty_line_before_the_total():
    lines = place_order(loyal_cart()).receipt().splitlines()
    assert lines[-2:] == ["  LOYALTY -4.58 USD", "  TOTAL 93.34 USD"]
    plain = place_order(plain_cart()).receipt()
    assert "LOYALTY" not in plain and plain.splitlines()[-1].startswith("  TOTAL ")

from shop import catalog


def expected(text):
    return sorted(sku for sku, row in catalog.PRODUCTS.items() if text in row[0].lower())


def test_search_ignores_case_and_returns_sorted_skus():
    assert expected("saw")
    assert catalog.search("saw") == catalog.search("SaW") == expected("saw")


def test_search_matches_part_of_a_name():
    assert catalog.search("compact") == expected("compact") and catalog.search("compact")


def test_surrounding_whitespace_is_ignored():
    assert catalog.search("  saw ") == catalog.search("saw")


def test_blank_text_returns_nothing():
    assert catalog.search("") == [] and catalog.search("   ") == []


def test_no_match_returns_an_empty_list():
    assert catalog.search("zzzzzz") == []

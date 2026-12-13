import pytest

from padel_recommender.prices.extract import extract_product, parse_price


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("129,95 €", 129.95),
        ("1.299,95", 1299.95),
        ("1,299.95", 1299.95),
        ("129.95", 129.95),
        (99, 99.0),
        ("0", None),
        ("", None),
        (None, None),
        ("abc", None),
    ],
)
def test_parse_price(raw, expected):
    assert parse_price(raw) == expected


JSONLD_PAGE = """
<html><head>
<script type="application/ld+json">
{"@context":"https://schema.org","@graph":[
  {"@type":"Organization","name":"Shop"},
  {"@type":"Product","name":"BULLPADEL VERTEX 04","image":["https://x/img.jpg"],
   "brand":{"@type":"Brand","name":"Bullpadel"},
   "offers":[{"@type":"Offer","price":"189.95","availability":"https://schema.org/OutOfStock"},
             {"@type":"Offer","price":"199.95","availability":"https://schema.org/InStock"}]}
]}
</script></head></html>
"""


def test_extract_jsonld_prefers_in_stock_offer():
    data = extract_product(JSONLD_PAGE)
    assert data.name == "BULLPADEL VERTEX 04"
    assert data.brand == "Bullpadel"
    assert data.image == "https://x/img.jpg"
    assert data.price == 199.95
    assert data.in_stock is True


def test_extract_falls_back_to_meta_tags():
    page = (
        '<meta property="og:image" content="//cdn.shop/pala.jpg">'
        '<meta property="product:price:amount" content="149,90">'
    )
    data = extract_product(page)
    assert data.price == 149.90
    assert data.image == "https://cdn.shop/pala.jpg"


def test_extract_aggregate_offer_and_out_of_stock():
    page = """<script type="application/ld+json">
    {"@type":"Product","name":"X","offers":{"@type":"AggregateOffer","lowPrice":"99.5",
     "availability":"http://schema.org/OutOfStock"}}</script>"""
    data = extract_product(page)
    assert data.price == 99.5
    assert data.in_stock is False


def test_extract_without_product_data():
    data = extract_product("<html><body>nothing</body></html>")
    assert data.price is None
    assert data.name == ""

from padel_recommender.http import FetchError
from padel_recommender.models import Offer
from padel_recommender.prices.live import refresh_offer, refresh_rackets

PAGE = """<script type="application/ld+json">
{"@type":"Product","name":"X","offers":{"@type":"Offer","price":"111.00",
 "availability":"https://schema.org/InStock"}}</script>"""


class FakeClient:
    def __init__(self, pages):
        self.pages = pages

    def get_text(self, url, use_cache=True):
        if url not in self.pages:
            raise FetchError(url)
        return self.pages[url]


def test_refresh_offer_updates_price():
    offer = Offer("padelnuestro", "https://a/x", 150.0, True, "2026-01-01")
    new = refresh_offer(offer, FakeClient({"https://a/x": PAGE}))
    assert new.price == 111.0 and new.live and new.checked_at != "2026-01-01"


def test_refresh_offer_keeps_snapshot_on_failure():
    offer = Offer("padelnuestro", "https://a/x", 150.0)
    assert refresh_offer(offer, FakeClient({})) is offer
    assert refresh_offer(offer, FakeClient({"https://a/x": "<html></html>"})) is offer


def test_refresh_rackets_in_place(catalog):
    racket = catalog[0]
    pages = {o.url: PAGE for o in racket.offers[:1]}
    assert refresh_rackets([racket], FakeClient(pages)) == 1
    assert racket.offers[0].price == 111.0
    assert not racket.offers[1].live

import time

from padel_recommender.http import FetchError, Response
from padel_recommender.models import Level, Offer, PlayStyle, UserProfile
from padel_recommender.prices.live import (
    recommend_with_live_prices,
    refresh_offer,
    refresh_rackets,
)


def page(price, stock="InStock"):
    return (
        '<script type="application/ld+json">{"@type":"Product","name":"X","offers":'
        f'{{"@type":"Offer","price":"{price}","availability":"https://schema.org/{stock}"}}}}'
        "</script>"
    ).encode()


class FakeClient:
    """Stands in for HttpClient: ``live`` pages download, ``cache`` pages are on disk."""

    def __init__(self, live=None, cache=None):
        self.live = live or {}
        self.cache = cache or {}
        self.calls = []

    def fetch(self, url, use_cache=True):
        self.calls.append(url)
        if url in self.live:
            return Response(self.live[url], time.time(), from_cache=False)
        if url in self.cache:
            return Response(self.cache[url], time.time() - 86400, from_cache=True, stale=True)
        raise FetchError(url)

    def cached(self, url):
        if url in self.cache:
            return Response(self.cache[url], time.time() - 86400, from_cache=True, stale=True)
        return None


def test_refresh_offer_updates_price():
    offer = Offer("padelnuestro", "https://a/x", 150.0, True, "2026-01-01")
    new = refresh_offer(offer, FakeClient(live={"https://a/x": page("111.00")}))
    assert new.price == 111.0 and new.live and new.checked_at != "2026-01-01"


def test_refresh_offer_uses_last_download_when_offline():
    offer = Offer("padelnuestro", "https://a/x", 150.0, True, "2026-01-01")
    new = refresh_offer(offer, FakeClient(cache={"https://a/x": page("120.00")}))
    assert new.price == 120.0 and not new.live and ":" in new.checked_at  # date + time


def test_refresh_offer_keeps_snapshot_without_anything():
    offer = Offer("padelnuestro", "https://a/x", 150.0)
    assert refresh_offer(offer, FakeClient()) is offer
    assert refresh_offer(offer, FakeClient(live={"https://a/x": b"<html></html>"})) is offer


def test_refresh_rackets_reports_live_cached_and_snapshot_prices(catalog):
    soft, power = catalog[0], catalog[5]
    pn_soft, zdp_soft = soft.offers
    pn_power, zdp_power = power.offers
    client = FakeClient(
        live={pn_soft.url: page("60"), pn_power.url: page("250")},
        cache={zdp_power.url: page("260")},
    )
    report = refresh_rackets([soft, power], client)
    assert (report.live, report.cached, report.snapshot) == (2, 1, 1)
    assert power.offers[1].price == 260.0 and not power.offers[1].live
    assert soft.offers[0].price == 60.0 and soft.offers[0].live


def test_recommend_with_live_prices_replaces_sold_out_picks(catalog):
    profile = UserProfile(level=Level.BEGINNER, play_style=PlayStyle.CONTROL)
    first = next(r for r in catalog if r.id == "soft-round")
    sold_out = {o.url: page("70", "OutOfStock") for o in first.offers}
    others = {o.url: page(o.price) for r in catalog if r is not first for o in r.offers}
    recs, _, report = recommend_with_live_prices(
        catalog, profile, client=FakeClient(live={**sold_out, **others})
    )
    ids = [r.racket.id for r in recs]
    assert "soft-round" not in ids
    assert len(recs) == 3
    assert report.live >= 6
    assert all(o.live for r in recs for o in r.racket.offers)


def test_unreachable_shop_is_not_asked_again():
    offers = [Offer("zonadepadel", f"https://down.example/{i}", 100.0) for i in range(4)]
    client = FakeClient()

    from padel_recommender.prices.live import _Refresher

    refresher = _Refresher(client)
    for offer in offers:
        refresher(offer)
    assert len(client.calls) == 1

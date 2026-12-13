"""Refresh offer prices at run time by reading the shops' public product pages.

Every product page that is downloaded is also kept on disk. When a shop can't
be reached (for example without an internet connection), the last downloaded
copy is used instead, and if there is none the catalog snapshot price stays.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime
from urllib.parse import urlsplit

from padel_recommender.http import FetchError, HttpClient, Response, cache_dir
from padel_recommender.models import Offer, Racket, Recommendation, UserProfile
from padel_recommender.prices.extract import extract_product

_client: HttpClient | None = None


def default_client() -> HttpClient:
    """Client for live prices: always tries to download, keeps a copy for offline use."""
    global _client
    if _client is None:
        _client = HttpClient(
            min_interval=1.0, timeout=8, retries=0, cache=cache_dir() / "pages", max_age=0
        )
    return _client


@dataclass
class RefreshReport:
    live: int = 0  # prices read from the shop just now
    cached: int = 0  # shop unreachable: last downloaded price used
    snapshot: int = 0  # shop unreachable and nothing downloaded before: catalog price kept

    @property
    def total(self) -> int:
        return self.live + self.cached + self.snapshot

    def add(self, other: RefreshReport) -> None:
        self.live += other.live
        self.cached += other.cached
        self.snapshot += other.snapshot


def _offer_from(offer: Offer, response: Response) -> Offer | None:
    product = extract_product(response.body.decode("utf-8", "ignore"))
    if product.price is None:
        return None
    fresh = not response.from_cache
    when = datetime.fromtimestamp(response.fetched_at)
    return replace(
        offer,
        price=product.price,
        in_stock=product.in_stock,
        checked_at=when.strftime("%Y-%m-%d" if fresh else "%Y-%m-%d %H:%M"),
        live=fresh,
    )


class _Refresher:
    def __init__(self, client: HttpClient) -> None:
        self.client = client
        self.unreachable: set[str] = set()
        self._lock = threading.Lock()

    def __call__(self, offer: Offer) -> Offer:
        host = urlsplit(offer.url).netloc
        with self._lock:
            skip = host in self.unreachable
        if not skip:
            try:
                response = self.client.fetch(offer.url)
            except FetchError:
                response = None
            if response is None or response.stale:
                with self._lock:
                    self.unreachable.add(host)  # don't wait on this shop again
            if response is not None:
                return _offer_from(offer, response) or offer
            return offer
        cached = self.client.cached(offer.url)
        return (_offer_from(offer, cached) if cached else None) or offer


def refresh_offer(offer: Offer, client: HttpClient | None = None) -> Offer:
    """Return the offer with today's price (or the last downloaded one, or unchanged)."""
    return _Refresher(client or default_client())(offer)


def refresh_rackets(rackets: Iterable[Racket], client: HttpClient | None = None) -> RefreshReport:
    """Refresh every offer of the given rackets in place.

    Requests to different shops run in parallel; requests to the same shop are
    throttled by the HTTP client. A shop that can't be reached is not retried
    for the remaining offers.
    """
    refresher = _Refresher(client or default_client())
    jobs = [(racket, i, offer) for racket in rackets for i, offer in enumerate(racket.offers)]
    report = RefreshReport()
    if not jobs:
        return report
    with ThreadPoolExecutor(max_workers=min(8, len(jobs))) as pool:
        results = list(pool.map(lambda job: refresher(job[2]), jobs))
    for (racket, i, old), new in zip(jobs, results, strict=True):
        racket.offers[i] = new
        if new.live:
            report.live += 1
        elif new is not old:
            report.cached += 1
        else:
            report.snapshot += 1
    return report


def recommend_with_live_prices(
    rackets: list[Racket],
    profile: UserProfile,
    top_n: int = 3,
    client: HttpClient | None = None,
    recommend: Callable | None = None,
    max_rounds: int = 3,
) -> tuple[list[Recommendation], list[str], RefreshReport]:
    """Recommend, refresh the prices of the picks, and re-rank with the new prices.

    If a pick turns out to be sold out everywhere or over budget with today's
    prices, the next best racket takes its place (and gets its prices refreshed).
    """
    if recommend is None:
        from padel_recommender.recommender import recommend
    client = client or default_client()
    report = RefreshReport()
    refreshed: set[str] = set()
    recs, notes = recommend(rackets, profile, top_n=top_n)
    for _ in range(max_rounds):
        pending = [r.racket for r in recs if r.racket.id not in refreshed]
        if not pending:
            break
        report.add(refresh_rackets(pending, client))
        refreshed.update(r.id for r in pending)
        recs, notes = recommend(rackets, profile, top_n=top_n)
    return recs, notes, report

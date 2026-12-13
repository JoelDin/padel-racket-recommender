"""Refresh offer prices at run time by reading the shops' public product pages."""

from __future__ import annotations

from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date

from padel_recommender.http import FetchError, HttpClient
from padel_recommender.models import Offer, Racket
from padel_recommender.prices.extract import extract_product

_client = HttpClient(min_interval=1.0, timeout=12, retries=1)


def refresh_offer(offer: Offer, client: HttpClient | None = None) -> Offer:
    """Return the offer with today's price, or the original offer if it can't be read."""
    try:
        page = (client or _client).get_text(offer.url, use_cache=False)
    except FetchError:
        return offer
    product = extract_product(page)
    if product.price is None:
        return offer
    return replace(
        offer,
        price=product.price,
        in_stock=product.in_stock,
        checked_at=date.today().isoformat(),
        live=True,
    )


def refresh_rackets(rackets: Iterable[Racket], client: HttpClient | None = None) -> int:
    """Refresh every offer of the given rackets in place. Returns how many were updated.

    Requests to different shops run in parallel; requests to the same shop are
    throttled by the HTTP client.
    """
    jobs = [(racket, i, offer) for racket in rackets for i, offer in enumerate(racket.offers)]
    if not jobs:
        return 0
    with ThreadPoolExecutor(max_workers=min(8, len(jobs))) as pool:
        results = list(pool.map(lambda job: refresh_offer(job[2], client), jobs))
    updated = 0
    for (racket, i, _), new in zip(jobs, results, strict=True):
        racket.offers[i] = new
        updated += new.live
    return updated

#!/usr/bin/env python3
"""Build ``src/padel_recommender/data/rackets.json`` from public shop pages.

Pipeline
--------
1. Crawl the racket category of Padel Nuestro, which publishes detailed specs
   (shape, balance, hardness, core, face, level, play type) for every racket.
2. Keep adult, in-stock rackets with complete specs (most popular first).
3. Read the racket listings of the other shops from pages their robots.txt
   allows (category pages or product sitemaps; never their search pages).
4. Match every racket against those listings by name, then read the matched
   product pages to get the current price and stock (schema.org data).

The crawler is polite: honest User-Agent, robots.txt, per-host delays and an
on-disk cache (``scripts/.raw``). Cached pages expire after 12 hours, so a
re-run within that window resumes quickly and a later run downloads everything
again; ``--refresh`` forces a full download right away.

Usage::

    python scripts/build_catalog.py --limit 300
    python scripts/build_catalog.py --refresh   # ignore the cache
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from padel_recommender.catalog import save_catalog  # noqa: E402
from padel_recommender.http import FetchError, HttpClient  # noqa: E402
from padel_recommender.models import (  # noqa: E402
    Audience,
    Balance,
    Hardness,
    Level,
    Offer,
    PlayStyle,
    Racket,
    Shape,
)
from padel_recommender.naming import (  # noqa: E402
    ACCESSORY_WORDS,
    _years,
    match_score,
    pretty_model,
    strip_accents,
    tokens,
)
from padel_recommender.prices.extract import extract_product  # noqa: E402

OUTPUT = ROOT / "src" / "padel_recommender" / "data" / "rackets.json"
RAW_CACHE = ROOT / "scripts" / ".raw"
TODAY = date.today().isoformat()
CACHE_MAX_AGE = 12 * 3600  # seconds
MATCH_THRESHOLD = 0.6

client = HttpClient(
    min_interval=1.0,
    cache=RAW_CACHE,
    max_age=CACHE_MAX_AGE,
    host_intervals={
        "www.zonadepadel.es": 5.0,  # Crawl-delay: 5 in robots.txt
        "www.tiendapadelpoint.com": 2.0,
    },
)


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def fetch(url: str) -> str:
    try:
        response = client.fetch(url)
    except FetchError as exc:
        log(f"  ! {exc}")
        return ""
    if response.stale:
        log(f"  ! could not download {url}, using the copy cached on {_when(response)}")
    return response.body.decode("utf-8", "ignore")


def _when(response) -> str:
    from datetime import datetime

    return datetime.fromtimestamp(response.fetched_at).strftime("%Y-%m-%d %H:%M")


# --------------------------------------------------------------------------- #
# 1-2. Padel Nuestro: reference catalog with specs                             #
# --------------------------------------------------------------------------- #
PN_LIST = "https://www.padelnuestro.com/palas-padel?p={page}"
PN_ITEM_RE = re.compile(r'class="product-item-link"\s+href="([^"]+)"\s*>\s*([^<]+?)\s*</a>')
PN_ATTR_RE = re.compile(
    r'description-attributes-label">\s*([^<]+?)\s*</span>\s*'
    r'<span class="description-attributes-value">\s*([^<]+?)\s*</span>'
)

SHAPES = {
    "redonda": Shape.ROUND,
    "lagrima": Shape.TEARDROP,
    "diamante": Shape.DIAMOND,
    "hibrida": Shape.HYBRID,
}
BALANCES = {"bajo": Balance.LOW, "medio": Balance.MEDIUM, "alto": Balance.HIGH}
HARDNESS = {"blanda": Hardness.SOFT, "media": Hardness.MEDIUM, "dura": Hardness.HARD}
STYLES = {
    "control": PlayStyle.CONTROL,
    "polivalente": PlayStyle.ALL_ROUND,
    "potencia": PlayStyle.POWER,
}
LEVELS = {
    "principiante": (Level.BEGINNER, Level.INTERMEDIATE),
    "avanzado": (Level.ADVANCED, Level.PRO),
    "profesional": (Level.PRO,),
}
MATERIAL_WORDS = {
    "carbono": "carbon",
    "fibra": "fibre",
    "vidrio": "glass",
    "blanda": "soft",
    "dura": "hard",
    "media": "medium",
    "grafeno": "graphene",
    "aluminizado": "aluminised",
    "eva": "EVA",
    "goma": "rubber",
    "hibrido": "hybrid",
    "hibrida": "hybrid",
    "y": "and",
    "de": "",
    "polietileno": "polyethylene",
    "basalto": "basalt",
    "aramida": "aramid",
    "titanio": "titanium",
    "foam": "foam",
    "mate": "matte",
    "brillo": "gloss",
    "rugosa": "rough",
    "lisa": "smooth",
    "arenosa": "sandy",
    "aluminio": "aluminium",
    "3d": "3D",
}


def _key(value: str) -> str:
    return strip_accents(value).lower().strip()


def _translate_part(part: str) -> str:
    if "fibra de vidrio" in part:
        part = part.replace("fibra de vidrio", "fibreglass")
    words: list[str] = []
    for word in part.split():
        if re.fullmatch(r"\d+k", word):
            words.insert(0, word.upper())
            continue
        if word.endswith("eva") and len(word) > 3:
            word = word[:-3].rstrip("-") + "-EVA"  # "multieva" / "x-eva" -> "multi-EVA" / "x-EVA"
        mapped = MATERIAL_WORDS.get(word, word)
        if mapped:
            words.append(mapped)
    return " ".join(words).replace("eva", "EVA").replace("EVAEVA", "EVA")


def translate_material(value: str) -> str:
    """'Fibra De Vidrio' -> 'fibreglass', 'Carbono 12k' -> '12K carbon'.

    Lists such as 'Carbono, Fibra De Vidrio' or '16K Aluminio + Carbono' are
    translated item by item and joined with "and".
    """
    parts = [_translate_part(p.strip()) for p in re.split(r"[,+/]| y ", _key(value))]
    parts = list(dict.fromkeys(p for p in parts if p))
    # Drop items already covered by a more specific one ("carbon" vs "16K carbon").
    parts = [p for p in parts if not any(p != q and p in q for q in parts)]
    return " and ".join(parts)


def _first(mapping: dict, raw: str):
    low = _key(raw)
    for word, value in mapping.items():
        if word in low:
            return value
    return None


def parse_pn_racket(url: str, page: str, rank: int) -> Racket | None:
    attrs = {k.strip(): html.unescape(v).strip() for k, v in PN_ATTR_RE.findall(page)}
    product = extract_product(page)
    if not product.name or product.price is None:
        return None
    jugador = _key(attrs.get("Jugador", ""))
    if "junior" in jugador or _key(attrs.get("Formato", "normal")) != "normal":
        return None
    shape = _first(SHAPES, attrs.get("Forma", ""))
    balance = _first(BALANCES, attrs.get("Balance", ""))
    hardness = _first(HARDNESS, attrs.get("Dureza", ""))
    style = _first(STYLES, attrs.get("Tipo de Juego", ""))
    levels: list[Level] = []
    for word, lvls in LEVELS.items():
        if word in _key(attrs.get("Nivel de Juego", "")):
            levels.extend(lvls)
    if not (shape and balance and hardness and levels):
        return None
    if style is None:  # derive from shape when the shop does not say
        style = {Shape.ROUND: PlayStyle.CONTROL, Shape.DIAMOND: PlayStyle.POWER}.get(
            shape, PlayStyle.ALL_ROUND
        )
    brand = (product.brand or attrs.get("Marca", "")).strip()
    if not brand:
        return None
    raw_name = product.name
    if _key(raw_name).startswith(_key(brand)):
        raw_name = raw_name[len(brand) :]
    model = pretty_model(raw_name.strip())
    brand = brand if not brand.isupper() else brand.title()
    audience = Audience.WOMEN if "mujer" in jugador and "hombre" not in jugador else Audience.UNISEX
    if audience == Audience.UNISEX and set(tokens(model)) & {"w"}:
        audience = Audience.WOMEN
    racket = Racket(
        id=re.sub(r"[^a-z0-9]+", "-", _key(f"{brand} {model}")).strip("-"),
        brand=brand,
        model=model,
        shape=shape,
        balance=balance,
        hardness=hardness,
        levels=tuple(sorted(set(levels), key=lambda lv: lv.rank)),
        play_style=style,
        audience=audience,
        core=translate_material(attrs.get("Núcleo", "")),
        face=translate_material(attrs.get("Cara", "")),
        finish=translate_material(attrs.get("Acabado", "")),
        image_url=product.image,
        offers=[
            Offer("padelnuestro", url, product.price, product.in_stock, TODAY),
        ],
    )
    racket._rank = rank  # type: ignore[attr-defined]
    racket._query = f"{brand} {product.name}"  # type: ignore[attr-defined]
    return racket


def crawl_padel_nuestro(max_pages: int) -> list[tuple[str, str]]:
    items: list[tuple[str, str]] = []
    seen: set[str] = set()
    for page in range(1, max_pages + 1):
        found = PN_ITEM_RE.findall(fetch(PN_LIST.format(page=page)))
        new = [(u, n) for u, n in found if u not in seen]
        if not new:
            break
        seen.update(u for u, _ in new)
        items.extend(new)
        log(f"  Padel Nuestro listing page {page}: {len(items)} rackets so far")
    return items


def load_reference(limit: int, max_pages: int) -> list[Racket]:
    log("[1/4] Reading the Padel Nuestro racket catalog")
    listing = crawl_padel_nuestro(max_pages)
    listing = [
        (u, n)
        for u, n in listing
        if not set(tokens(n)) & (ACCESSORY_WORDS | {"junior", "jr", "kids", "nino", "nina"})
    ]
    rackets: list[Racket] = []
    ids: set[str] = set()
    for rank, (url, _name) in enumerate(listing):
        if len(rackets) >= limit:
            break
        racket = parse_pn_racket(url, fetch(url), rank)
        if racket is None or racket.id in ids or not racket.offers[0].in_stock:
            continue
        ids.add(racket.id)
        rackets.append(racket)
        if len(rackets) % 25 == 0:
            log(f"  {len(rackets)} rackets with full specs")
    log(f"  -> {len(rackets)} rackets selected")
    return rackets


# --------------------------------------------------------------------------- #
# 3. Listings of the other shops                                               #
# --------------------------------------------------------------------------- #
Listing = list[tuple[str, str]]  # (url, name as published by the shop)


PAGE_LINK_RE = re.compile(r"[?&](?:amp;)?page=(\d+)")


def _paginate(template: str, parse: Callable[[str], Listing], max_pages: int) -> Listing:
    """Follow ``?page=N`` up to the last page announced by the shop's own pager.

    Shops often keep answering past the last page (with a rotating widget of
    featured products), so an empty page cannot be relied on to stop.
    """
    out: Listing = []
    seen: set[str] = set()
    last_page = 1
    page = 1
    while page <= min(last_page, max_pages):
        html_page = fetch(template.format(page=page))
        last_page = max([last_page, *(int(n) for n in PAGE_LINK_RE.findall(html_page))])
        found = [(u, n) for u, n in parse(html_page) if u not in seen]
        if not found:
            break
        seen.update(u for u, _ in found)
        out.extend(found)
        page += 1
    return out


def _slug_name(url: str) -> str:
    slug = url.rstrip("/").rsplit("/", 1)[-1]
    slug = re.sub(r"\.html$", "", slug)
    slug = re.sub(r"^\d+-", "", slug)  # PrestaShop id prefix
    slug = re.sub(r"-\d$", "", slug)  # OpenCart duplicate suffix
    return slug.replace("-", " ")


def listing_zonadepadel(max_pages: int) -> Listing:
    item_re = re.compile(r'class="h3 product-title"\s*>\s*<a href="([^"]+)"[^>]*>([^<]+)</a>')

    def parse(page: str) -> Listing:
        # Only the main product grid: skip "featured" carousels elsewhere on the page.
        start = page.find('id="js-product-list"')
        end = page.find('id="js-product-list-bottom"', start)
        if start != -1:
            page = page[start : end if end != -1 else None]
        return [(u, html.unescape(n)) for u, n in item_re.findall(page)]

    out: Listing = []
    for category in (
        "118-palas-de-padel-de-control",
        "119-palas-de-padel-polivalentes",
        "120-palas-de-padel-de-potencia",
        "102-pala-padel-mujer",
    ):
        out.extend(
            _paginate(f"https://www.zonadepadel.es/{category}?page={{page}}", parse, max_pages)
        )
    return list(dict.fromkeys(out))


def listing_padelpoint(_max_pages: int) -> Listing:
    xml = fetch("https://www.tiendapadelpoint.com/sitemaps/sitemap_es-es_productos-1.xml")
    urls = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml)
    return [(u, _slug_name(u)) for u in urls if "/pala-" in u]


SOURCES: dict[str, Callable[[int], Listing]] = {
    "zonadepadel": listing_zonadepadel,
    "padelpoint": listing_padelpoint,
}


# --------------------------------------------------------------------------- #
# 4. Matching + prices                                                         #
# --------------------------------------------------------------------------- #
# A match must cost between 60% and 160% of the reference price, or between 75% and 133%
# when only one of the two names states a season (it could be another season's model).
PRICE_BAND = (0.6, 1.6)
PRICE_BAND_SEASON_UNSURE = (0.75, 1.33)
MAX_CANDIDATES = 3


def candidates(query: str, listing: Listing) -> list[tuple[str, str, float]]:
    """Listings that may be the same racket, best first (near-ties kept together)."""
    scored = [(u, n, match_score(query, n)) for u, n in listing]
    scored = [c for c in scored if c[2] >= MATCH_THRESHOLD]
    scored.sort(key=lambda c: -c[2])
    if not scored:
        return []
    top = scored[0][2]
    return [c for c in scored if c[2] >= top - 0.05][:MAX_CANDIDATES]


def collect_offers(store: str, rackets: list[Racket], max_pages: int) -> int:
    listing = SOURCES[store](max_pages)
    log(f"  {store}: {len(listing)} racket listings")
    added = 0
    for racket in rackets:
        query = racket._query  # type: ignore[attr-defined]
        reference = racket.offers[0].price
        best: tuple[float, Offer] | None = None
        for url, _name, _score in candidates(query, listing):
            product = extract_product(fetch(url))
            if product.price is None:
                continue
            if product.name and match_score(query, product.name) == 0:
                continue  # the product page title disagrees with the listing
            ratio = product.price / reference
            band = PRICE_BAND
            if bool(_years(set(tokens(query)))) != bool(_years(set(tokens(product.name or _name)))):
                band = PRICE_BAND_SEASON_UNSURE
            if not band[0] <= ratio <= band[1]:
                continue  # implausible price: probably another season or a pack
            distance = abs(product.price - reference)
            if best is None or distance < best[0]:
                best = (distance, Offer(store, url, product.price, product.in_stock, TODAY))
        if best is not None:
            racket.offers.append(best[1])
            added += 1
    log(f"  {store}: {added} offers matched")
    return added


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, default=300, help="max rackets in the catalog")
    parser.add_argument("--max-pages", type=int, default=40, help="max listing pages per source")
    parser.add_argument("--stores", default=",".join(SOURCES), help="comma separated store ids")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="download every page again, ignoring the 12-hour cache",
    )
    args = parser.parse_args()
    if args.refresh:
        client.max_age = 0

    rackets = load_reference(args.limit, args.max_pages)
    stores = [s for s in args.stores.split(",") if s]
    log(f"[2/4] Matching against {', '.join(stores)}")
    with ThreadPoolExecutor(max_workers=len(stores) or 1) as pool:
        list(pool.map(lambda s: collect_offers(s, rackets, args.max_pages), stores))

    log("[3/4] Sorting")
    rackets.sort(key=lambda r: r._rank)  # type: ignore[attr-defined]
    for i, racket in enumerate(rackets):
        racket.popularity = round(1 - i / max(len(rackets) - 1, 1), 3)
    log("[4/4] Writing catalog")
    save_catalog(
        rackets,
        args.output,
        generated_at=TODAY,
        currency="EUR",
        sources=["padelnuestro", *stores],
        note="Prices are a snapshot taken on generated_at; use --live-prices to refresh.",
    )
    with_offers = sum(len(r.offers) > 1 for r in rackets)
    total = sum(len(r.offers) for r in rackets)
    log(
        f"Done: {len(rackets)} rackets, {total} offers ({with_offers} in 2+ shops) -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

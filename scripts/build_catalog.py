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

    python scripts/build_catalog.py --limit 300   # only the first 300 rackets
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
    return _new_racket(
        product,
        brand=product.brand or attrs.get("Marca", ""),
        jugador=jugador,
        offer=Offer("padelnuestro", url, product.price, product.in_stock, TODAY),
        rank=rank,
        shape=shape,
        balance=balance,
        hardness=hardness,
        levels=tuple(sorted(set(levels), key=lambda lv: lv.rank)),
        play_style=style,
        core=translate_material(attrs.get("Núcleo", "")),
        face=translate_material(attrs.get("Cara", "")),
        finish=translate_material(attrs.get("Acabado", "")),
    )


# Brand spellings that differ between shops ("Dunlop Padel", "Star Vie"...).
# Zona de Padel writes Enebe as "Nb" (it sounds the same in Spanish).
BRAND_ALIASES = {"nb": "Enebe", "star vie": "StarVie"}
KNOWN_BRANDS: dict[str, str] = {}  # filled with Padel Nuestro's spellings, the reference


def canonical_brand(brand: str) -> str:
    key = _key(brand)
    if key in BRAND_ALIASES:
        return BRAND_ALIASES[key]
    for candidate in (key, re.sub(r"\s+padel$", "", key)):
        if candidate in KNOWN_BRANDS:
            return KNOWN_BRANDS[candidate]
    return brand


def _brand_spellings(brand: str) -> set[str]:
    key = _key(brand)
    spellings = {key, key + " padel", key.replace(" ", ""), key.replace("-", " ")}
    spellings |= {alias for alias, name in BRAND_ALIASES.items() if name == brand}
    return spellings


def _new_racket(
    product, brand: str, jugador: str, offer: Offer, rank: int, **specs
) -> Racket | None:
    """Build a Racket from a shop's product page data and its parsed specs."""
    brand = canonical_brand(brand.strip())
    if not brand or not product.name:
        return None
    raw_name = re.sub(r"^pala\s+(de\s+padel\s+)?", "", product.name.strip(), flags=re.I)
    for alias in sorted(_brand_spellings(brand), key=len, reverse=True):
        if _key(raw_name).startswith(alias + " "):
            raw_name = raw_name[len(alias) :]
            break
    model = pretty_model(raw_name.strip())
    if not model:
        return None
    brand = brand if not brand.isupper() else brand.title()
    audience = Audience.WOMEN if "mujer" in jugador and "hombre" not in jugador else Audience.UNISEX
    if audience == Audience.UNISEX and set(tokens(model)) & {"w"}:
        audience = Audience.WOMEN
    racket = Racket(
        id=re.sub(r"[^a-z0-9]+", "-", _key(f"{brand} {model}")).strip("-"),
        brand=brand,
        model=model,
        audience=audience,
        image_url=product.image,
        offers=[offer],
        **specs,
    )
    racket._rank = rank  # type: ignore[attr-defined]
    racket._query = f"{brand} {product.name}"  # type: ignore[attr-defined]
    return racket


# Zona de Padel product pages list their specs as "info-name: info-value" pairs.
ZDP_INFO_RE = re.compile(
    r'<span class="info-name">\s*([^<:]+?):?\s*</span>\s*'
    r'<span class="info-value">\s*([^<]*?)\s*</span>'
)
ZDP_HARDNESS = {"blando": Hardness.SOFT, "medio": Hardness.MEDIUM, "duro": Hardness.HARD}
ZDP_LEVELS = {
    "iniciacion": (Level.BEGINNER, Level.INTERMEDIATE),
    "intermedio": (Level.INTERMEDIATE,),
    "avanzado": (Level.ADVANCED, Level.PRO),
    "profesional": (Level.PRO,),
}


def _values(value: str) -> list[str]:
    return [v for v in (w.strip() for w in _key(value).split(",")) if v]


def parse_zdp_racket(url: str, page: str, rank: int) -> Racket | None:
    """A racket from a Zona de Padel product page.

    Zona de Padel gives shape, level, play style, feel, core and main material,
    but no balance: it is derived from the shape (compared against the rackets
    both shops sell, that is right most of the time). A feel listed as a range
    ("Duro, Medio") counts as medium, which is how Padel Nuestro rates most of them.
    """
    info = {k.strip(): html.unescape(v).strip() for k, v in ZDP_INFO_RE.findall(page)}
    product = extract_product(page)
    if product.price is None or not product.in_stock:
        return None
    jugador = _key(info.get("Jugador", ""))
    if "nino" in jugador or "junior" in jugador:
        return None
    shape = _first(SHAPES, info.get("Forma", ""))
    feels = [ZDP_HARDNESS[v] for v in _values(info.get("Tacto", "")) if v in ZDP_HARDNESS]
    hardness = feels[0] if len(feels) == 1 else (Hardness.MEDIUM if feels else None)
    styles = [STYLES[v] for v in _values(info.get("Juego", "")) if v in STYLES]
    levels = sorted(
        {lv for v in _values(info.get("Nivel", "")) for lv in ZDP_LEVELS.get(v, ())},
        key=lambda lv: lv.rank,
    )
    if not (shape and hardness and levels):
        return None
    if len(styles) == 1:
        style = styles[0]
    elif styles:
        style = PlayStyle.ALL_ROUND
    else:
        style = {Shape.ROUND: PlayStyle.CONTROL, Shape.DIAMOND: PlayStyle.POWER}.get(
            shape, PlayStyle.ALL_ROUND
        )
    if shape == Shape.DIAMOND:
        balance = Balance.HIGH
    elif shape == Shape.ROUND and style == PlayStyle.CONTROL:
        balance = Balance.LOW
    else:
        balance = Balance.MEDIUM
    return _new_racket(
        product,
        brand=product.brand or "",
        jugador=jugador,
        offer=Offer("zonadepadel", url, product.price, product.in_stock, TODAY),
        rank=rank,
        shape=shape,
        balance=balance,
        hardness=hardness,
        levels=tuple(levels),
        play_style=style,
        core=translate_material(info.get("Núcleo", "")),
        face=translate_material(info.get("Material Principal", "")),
        weight=_weight(info.get("Peso", "")),
    )


def _weight(value: str) -> str:
    """'360-375 gr.' -> '360-375 g'."""
    match = re.search(r"\d{3}(\s*-\s*\d{3})?", value)
    return f"{match.group(0).replace(' ', '')} g" if match else ""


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
    log("[1/5] Reading the Padel Nuestro racket catalog")
    listing = crawl_padel_nuestro(max_pages)
    listing = [
        (u, n)
        for u, n in listing
        if not set(tokens(n)) & (ACCESSORY_WORDS | {"junior", "jr", "kids", "nino", "nina"})
    ]
    rackets: list[Racket] = []
    ids: set[str] = set()
    for rank, (url, _name) in enumerate(listing):
        if limit and len(rackets) >= limit:
            break
        racket = parse_pn_racket(url, fetch(url), rank)
        # Rackets sold out at Padel Nuestro are kept for now: another shop may have them.
        if racket is None or racket.id in ids:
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


def _name_without_year(racket: Racket) -> tuple[str, bool]:
    toks = tokens(f"{racket.brand} {racket.model}".replace("+", " plus "))
    years = _years(set(toks))
    return " ".join(t for t in toks if t not in years), bool(years)


def _same_as_known(racket: Racket, known: list[Racket]) -> bool:
    """True if a known racket has the same name except for a year only one of them states.

    Padel Nuestro often leaves the season out of the name ("Bullpadel Vertex 04"),
    while Zona de Padel writes it ("Bullpadel Vertex 04 2025").
    """
    name, has_year = _name_without_year(racket)
    for other in known:
        other_name, other_has_year = _name_without_year(other)
        if name == other_name and not (has_year and other_has_year):
            return True
    return False


def load_zdp_extras(rackets: list[Racket], max_pages: int) -> list[Racket]:
    """Rackets that Zona de Padel sells and Padel Nuestro does not."""
    log("[3/5] Adding rackets only Zona de Padel sells")
    listing = listing_zonadepadel(max_pages)
    taken = {o.url for r in rackets for o in r.offers}
    known = [(r.offers[0].url, r._query) for r in rackets]  # type: ignore[attr-defined]
    ids = {r.id for r in rackets}
    extras: list[Racket] = []
    skip_words = ACCESSORY_WORDS | {"junior", "jr", "kids", "nino", "nina"}
    for i, (url, name) in enumerate(listing):
        if url in taken or set(tokens(name)) & skip_words:
            continue
        if candidates(name, known):
            continue  # most likely a racket we already have, under a slightly different name
        racket = parse_zdp_racket(url, fetch(url), 100_000 + i)
        if racket is None or racket.id in ids or _same_as_known(racket, rackets):
            continue
        ids.add(racket.id)
        extras.append(racket)
    log(f"  -> {len(extras)} extra rackets from Zona de Padel")
    return extras


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--limit", type=int, default=0, help="max rackets to read (default 0: all of them)"
    )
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
    KNOWN_BRANDS.update({_key(r.brand): r.brand for r in rackets})
    stores = [s for s in args.stores.split(",") if s]
    log(f"[2/5] Matching against {', '.join(stores)}")
    with ThreadPoolExecutor(max_workers=len(stores) or 1) as pool:
        list(pool.map(lambda s: collect_offers(s, rackets, args.max_pages), stores))

    if "zonadepadel" in stores and not args.limit:
        extras = load_zdp_extras(rackets, args.max_pages)
        for store in stores:
            if store != "zonadepadel":
                collect_offers(store, extras, args.max_pages)
        rackets += extras

    before = len(rackets)
    rackets = [r for r in rackets if any(o.in_stock for o in r.offers)]
    log(f"  {before - len(rackets)} rackets dropped: sold out in every shop")

    log("[4/5] Sorting")
    rackets.sort(key=lambda r: r._rank)  # type: ignore[attr-defined]
    # Popularity: position in the catalog of the shop the racket was read from
    # (Padel Nuestro, or Zona de Padel for the rackets only it sells).
    for source in {r.offers[0].store for r in rackets}:
        group = [r for r in rackets if r.offers[0].store == source]
        for i, racket in enumerate(group):
            racket.popularity = round(1 - i / max(len(group) - 1, 1), 3)
    log("[5/5] Writing catalog")
    save_catalog(
        rackets,
        args.output,
        generated_at=TODAY,
        currency="EUR",
        sources=["padelnuestro", *stores],
        note="Prices are a snapshot taken on generated_at; the app refreshes them live.",
    )
    with_offers = sum(len(r.offers) > 1 for r in rackets)
    total = sum(len(r.offers) for r in rackets)
    log(
        f"Done: {len(rackets)} rackets, {total} offers ({with_offers} in 2+ shops) -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

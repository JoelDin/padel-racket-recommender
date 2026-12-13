"""Extract product data (price, stock, image, name) from a public product page.

Every shop we support publishes standard schema.org ``Product`` data (JSON-LD) or
Open Graph / microdata price tags, so a single parser covers them all.
"""

from __future__ import annotations

import html as html_lib
import json
import re
from dataclasses import dataclass
from typing import Any

_JSONLD_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.S | re.I
)
_META_PRICE_RE = re.compile(
    r'<meta[^>]+(?:property|name|itemprop)=["\'](?:product:price:amount|og:price:amount|price)["\']'
    r'[^>]*content=["\']([\d.,]+)["\']',
    re.I,
)
_META_PRICE_REV_RE = re.compile(
    r'<meta[^>]+content=["\']([\d.,]+)["\'][^>]*'
    r'(?:property|name|itemprop)=["\'](?:product:price:amount|og:price:amount|price)["\']',
    re.I,
)
_OG_IMAGE_RE = re.compile(r'<meta[^>]+property=["\']og:image["\'][^>]*content=["\']([^"\']+)', re.I)


@dataclass
class ProductData:
    name: str = ""
    price: float | None = None
    in_stock: bool = True
    image: str = ""
    description: str = ""
    brand: str = ""


def parse_price(value: Any) -> float | None:
    """Parse ``"1.299,95"``, ``"129.95"``, ``129.95`` or ``"129,95 €"`` into a float."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    text = re.sub(r"[^\d.,]", "", str(value))
    if not text:
        return None
    if "," in text and "." in text:
        # The last separator is the decimal one.
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        whole, _, dec = text.rpartition(",")
        text = f"{whole.replace(',', '')}.{dec}" if len(dec) <= 2 else text.replace(",", "")
    elif text.count(".") > 1:
        whole, _, dec = text.rpartition(".")
        text = f"{whole.replace('.', '')}.{dec}"
    try:
        price = float(text)
    except ValueError:
        return None
    return price if price > 0 else None


def _iter_nodes(data: Any):
    """Yield every dict inside a JSON-LD payload (handles @graph and nested lists)."""
    if isinstance(data, list):
        for item in data:
            yield from _iter_nodes(item)
    elif isinstance(data, dict):
        yield data
        for key in ("@graph", "mainEntity", "itemListElement", "hasVariant"):
            if key in data:
                yield from _iter_nodes(data[key])


def _is_type(node: dict, name: str) -> bool:
    t = node.get("@type")
    return name in t if isinstance(t, list) else t == name


def _offer_price(offers: Any) -> tuple[float | None, bool | None]:
    best: float | None = None
    stock: bool | None = None
    for offer in _iter_nodes(offers):
        price = parse_price(offer.get("price") or offer.get("lowPrice"))
        if price is None and isinstance(offer.get("priceSpecification"), dict):
            price = parse_price(offer["priceSpecification"].get("price"))
        if price is None:
            continue
        availability = str(offer.get("availability", "")).lower()
        available = not any(w in availability for w in ("outofstock", "soldout", "discontinued"))
        # Prefer the cheapest in-stock offer.
        if best is None or (available and not stock) or (available == stock and price < best):
            best, stock = price, available
    return best, stock


def _first_image(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list) and value:
        return _first_image(value[0])
    if isinstance(value, dict):
        return str(value.get("url") or value.get("contentUrl") or "")
    return ""


def extract_product(page: str) -> ProductData:
    data = ProductData()
    for raw in _JSONLD_RE.findall(page):
        try:
            payload = json.loads(raw.strip())
        except json.JSONDecodeError:
            # Some shops emit invalid JSON (control characters, trailing commas).
            try:
                payload = json.loads(re.sub(r"[\x00-\x1f]", " ", raw.strip()))
            except json.JSONDecodeError:
                continue
        for node in _iter_nodes(payload):
            if not (_is_type(node, "Product") or _is_type(node, "ProductGroup")):
                continue
            data.name = data.name or html_lib.unescape(str(node.get("name", ""))).strip()
            data.image = data.image or _first_image(node.get("image"))
            data.description = data.description or html_lib.unescape(
                str(node.get("description", ""))
            )
            brand = node.get("brand")
            if isinstance(brand, dict):
                brand = brand.get("name")
            data.brand = data.brand or (str(brand) if brand else "")
            if data.price is None:
                price, stock = _offer_price(node.get("offers"))
                if price is not None:
                    data.price = price
                    data.in_stock = stock if stock is not None else True
    if data.price is None:
        match = _META_PRICE_RE.search(page) or _META_PRICE_REV_RE.search(page)
        if match:
            data.price = parse_price(match.group(1))
    if not data.image:
        match = _OG_IMAGE_RE.search(page)
        if match:
            data.image = html_lib.unescape(match.group(1))
    if data.image.startswith("//"):
        data.image = "https:" + data.image
    return data

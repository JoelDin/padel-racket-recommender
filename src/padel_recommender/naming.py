"""Racket name helpers: pretty English names, normalisation and cross-shop matching.

Each shop names the same racket slightly differently, e.g.::

    Padel Nuestro   BULLPADEL VERTEX 04 25
    Zona de Padel   Bullpadel Vertex 04 2025
    Street Padel    /products/bullpadel-vertex-04-25-113772-p

``match_score`` decides whether two names describe the same product.
"""

from __future__ import annotations

import re
import unicodedata

# Spanish words found in shop product names, translated for the English UI.
_TRANSLATIONS = {
    "mujer": "Woman",
    "w": "Woman",
    "woman": "Woman",
    "negro": "Black",
    "negra": "Black",
    "blanco": "White",
    "blanca": "White",
    "gris": "Grey",
    "rojo": "Red",
    "roja": "Red",
    "azul": "Blue",
    "verde": "Green",
    "amarillo": "Yellow",
    "amarilla": "Yellow",
    "naranja": "Orange",
    "rosa": "Pink",
    "morado": "Purple",
    "morada": "Purple",
    "oscuro": "Dark",
    "oscura": "Dark",
    "claro": "Light",
    "plata": "Silver",
    "dorado": "Gold",
    "dorada": "Gold",
    "turquesa": "Turquoise",
    "fucsia": "Fuchsia",
    "lila": "Lilac",
    "y": "and",
}
COLOR_WORDS = {
    "black", "white", "grey", "gray", "red", "blue", "green", "yellow", "orange", "pink",
    "purple", "dark", "silver", "gold", "turquoise", "fuchsia", "lilac", "navy",
    "negro", "negra", "blanco", "blanca", "gris", "rojo", "roja", "azul", "verde", "amarillo",
    "amarilla", "naranja", "rosa", "morado", "morada", "oscuro", "oscura", "plata", "dorado",
    "dorada", "turquesa", "fucsia", "lila", "claro",
}  # fmt: skip
_KEEP_UPPER = {"ctr", "pwr", "ltd", "geo", "cmf", "lt", "x", "hrd", "dna", "bb", "ml", "sw"}
# Tokens that turn a racket into a *different* product (variants or accessories).
VARIANT_WORDS = {
    "light", "lite", "comfort", "control", "power", "pwr", "ctr", "hybrid", "hyb", "pro",
    "team", "elite", "junior", "jr", "edition", "ltd", "limited", "w", "soft", "hard", "air",
    "attack", "technical", "tech", "plus", "max", "ultra", "geo", "carbon", "x", "lt",
    "advance", "advanced", "master", "mini", "kids", "kid", "nino", "nina", "infantil",
    "tour", "final", "finals", "premier", "se", "special", "mx", "evo", "motion", "boy", "girl",
    "touch", "speed", "extreme", "radical", "gravity", "comp", "competition", "woman",
}  # fmt: skip
ACCESSORY_WORDS = {
    "pack", "llavero", "mochila", "paletero", "funda", "protector", "overgrip", "grip",
    "bolsa", "camiseta", "zapatillas", "zapatilla", "bote", "pelotas", "pelota", "cordon",
    "munequera", "gorra", "visera", "calcetines", "bag", "backpack", "keychain", "cover",
    "regalo", "kit", "lote", "toalla", "short", "falda", "polo", "sudadera",
}  # fmt: skip
_NOISE = {"pala", "palas", "padel", "racket", "raqueta", "de", "the", "smu", "p", "con", "and"}


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def pretty_model(model: str) -> str:
    """``"VERTEX 04 25 MUJER NEGRO"`` -> ``"Vertex 04 2025 Woman Black"``."""
    out = []
    words = model.split()
    for i, raw in enumerate(words):
        if i and re.fullmatch(r"2[3-9]", raw):  # season written as two digits
            out.append(f"20{raw}")
            continue
        low = strip_accents(raw).lower()
        if low in _TRANSLATIONS:
            out.append(_TRANSLATIONS[low])
        elif any(ch.isdigit() for ch in raw) or low in _KEEP_UPPER:
            out.append(raw.upper())
        elif raw.isupper() or raw.islower():
            out.append(raw.capitalize())
        else:
            out.append(raw)
    return " ".join(out)


def tokens(name: str) -> list[str]:
    """Normalised tokens used for matching."""
    text = strip_accents(name).lower()
    text = re.sub(r"[^a-z0-9.]+", " ", text).replace(".", "")
    out: list[str] = []
    for tok in text.split():
        if tok in _NOISE:
            continue
        if re.fullmatch(r"20\d\d", tok):  # 2025 -> 25, as Padel Nuestro writes years
            tok = tok[2:]
        elif re.fullmatch(r"\d{5,}", tok) or re.fullmatch(r"[a-z]?\d{5,}[a-z]?", tok):
            continue  # SKU / product codes
        if tok in ("mujer", "woman", "women", "womens"):
            tok = "w"
        if tok == "v" and out and out[-1].isdigit():
            continue
        out.append(tok)
    return out


def _years(toks: list[str]) -> set[str]:
    """Two-digit tokens that look like season years (23..29)."""
    return {t for t in toks if re.fullmatch(r"2[3-9]", t)}


def match_score(query: str, candidate: str) -> float:
    """Similarity in [0, 1] between a reference racket name and a shop listing.

    Returns 0 when the candidate is clearly another product: an accessory or a
    pack, another season, another model number, or a variant such as "Light",
    "Woman", "CTR" or "Tour Final". Harmless extra words (player names, colours)
    and a season year present on only one side lower the score a little.
    """
    q = tokens(query)
    c = tokens(candidate)
    if not q or not c:
        return 0.0
    qs, cs = set(q), set(c)
    if cs & ACCESSORY_WORDS and not qs & ACCESSORY_WORDS:
        return 0.0
    qy, cy = _years(qs), _years(cs)
    if qy and cy and qy != cy:
        return 0.0
    core_q = qs - COLOR_WORDS - qy
    if not core_q <= cs:
        return 0.0
    extra = cs - qs - COLOR_WORDS - cy
    if extra & VARIANT_WORDS:
        return 0.0
    if any(ch.isdigit() for tok in extra for ch in tok):
        return 0.0  # another model number ("st4", "05"...)
    # Colour words only count when both sides mention colours.
    if (qs & COLOR_WORDS) and (cs & COLOR_WORDS) and not (qs & COLOR_WORDS) <= cs:
        return 0.0
    score = 1.0 - 0.04 * len(extra) - (0.1 if qy != cy else 0.0)
    return max(score, 0.0)


def family_key(brand: str, model: str) -> str:
    """Model line used to keep recommendations varied.

    ``("Bullpadel", "Vertex 04 2025 Woman")`` and ``("Bullpadel", "Vertex 05")``
    both give ``"bullpadel vertex"``; colours and seasons are ignored.
    """
    brand_toks = tokens(brand)
    model_toks = [
        t
        for t in tokens(model)
        if t not in COLOR_WORDS and t != "w" and not re.fullmatch(r"2[3-9]", t)
    ]
    return " ".join(brand_toks + model_toks[:1])

"""Tests for the offline parts of scripts/build_catalog.py (no network)."""

import importlib.util
from pathlib import Path

import pytest

from padel_recommender.models import Audience, Balance, Hardness, Level, PlayStyle, Shape

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "build_catalog.py"
spec = importlib.util.spec_from_file_location("build_catalog", SCRIPT)
build = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build)


def attr(label: str, value: str) -> str:
    return (
        f'<span class="description-attributes-label">{label}</span> '
        f'<span class="description-attributes-value"> {value} </span>'
    )


def pn_page(**overrides) -> str:
    attrs = {
        "Marca": "Bullpadel",
        "Balance": "Alto",
        "Núcleo": "Multieva",
        "Cara": "Carbono 12k",
        "Formato": "Normal",
        "Dureza": "Dura",
        "Nivel de Juego": "Avanzado / Competición, Profesional",
        "Acabado": "Mate",
        "Forma": "Diamante",
        "Tipo de Juego": "Potencia",
        "Jugador": "Hombre",
    }
    attrs.update(overrides)
    jsonld = (
        '<script type="application/ld+json">{"@type":"Product","name":"BULLPADEL VERTEX 04 25",'
        '"image":"https://img/x.jpg","brand":{"@type":"Brand","name":"Bullpadel"},'
        '"offers":{"@type":"Offer","price":134.95,"availability":"https://schema.org/InStock"}}'
        "</script>"
    )
    return jsonld + "".join(attr(k, v) for k, v in attrs.items() if v is not None)


def test_parse_pn_racket_maps_specs_to_english():
    racket = build.parse_pn_racket("https://pn/vertex", pn_page(), rank=0)
    assert racket.brand == "Bullpadel"
    assert racket.model == "Vertex 04 2025"
    assert racket.id == "bullpadel-vertex-04-2025"
    assert (racket.shape, racket.balance, racket.hardness) == (
        Shape.DIAMOND,
        Balance.HIGH,
        Hardness.HARD,
    )
    assert racket.play_style == PlayStyle.POWER
    assert racket.levels == (Level.ADVANCED, Level.PRO)
    assert racket.core == "multi-EVA"
    assert racket.face == "12K carbon"
    assert racket.offers[0].price == 134.95


def test_parse_pn_racket_women_and_derived_style():
    racket = build.parse_pn_racket(
        "https://pn/x", pn_page(Jugador="Mujer", **{"Tipo de Juego": None, "Forma": "Redonda"}), 0
    )
    assert racket.audience == Audience.WOMEN
    assert racket.play_style == PlayStyle.CONTROL  # derived from the round shape


@pytest.mark.parametrize("override", [{"Jugador": "Junior"}, {"Formato": "Junior"}, {"Forma": ""}])
def test_parse_pn_racket_rejects_junior_or_incomplete(override):
    assert build.parse_pn_racket("https://pn/x", pn_page(**override), 0) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Fibra De Vidrio", "fibreglass"),
        ("Carbono 3k y Aramida", "3K carbon and aramid"),
        ("Hard Eva", "hard EVA"),
        ("Multieva", "multi-EVA"),
        ("X-Eva", "x-EVA"),
        ("Carbono, Fibra De Vidrio", "carbon and fibreglass"),
        ("16K Aluminio + Carbono", "16K aluminium and carbon"),
        ("Brillo, Mate", "gloss and matte"),
        ("Aluminio + Carbono, Carbono 16k", "aluminium and 16K carbon"),
    ],
)
def test_translate_material(raw, expected):
    assert build.translate_material(raw) == expected


def test_slug_name():
    assert build._slug_name("https://z.es/bullpadel/13548-bullpadel-vertex-05-2026.html") == (
        "bullpadel vertex 05 2026"
    )
    assert build._slug_name("https://t.com/pala-bullpadel-ionic-power-2027-1") == (
        "pala bullpadel ionic power 2027"
    )


def test_paginate_stops_at_last_announced_page(monkeypatch):
    pages = {
        1: '<a href="?page=2">2</a> A B',
        2: '<a href="?page=1">1</a> C',
        3: "WIDGET",  # shops keep answering past the end with featured products
    }
    calls = []

    def fake_fetch(url):
        page = int(url.rsplit("=", 1)[1])
        calls.append(page)
        return pages[page]

    monkeypatch.setattr(build, "fetch", fake_fetch)

    def parse(html):
        return [(f"https://shop/{w}", w) for w in html.split() if w.isupper() and len(w) <= 6]

    result = build._paginate("https://shop/list?page={page}", parse, max_pages=10)
    assert [name for _, name in result] == ["A", "B", "C"]
    assert calls == [1, 2]


def test_candidates_keep_near_ties_only():
    listing = [
        ("u1", "Bullpadel Vertex 05 2026"),
        ("u2", "Bullpadel Vertex 05 2027"),
        ("u3", "Bullpadel Vertex 05 Woman 2026"),
        ("u4", "Pack Bullpadel Vertex 05 2026"),
    ]
    urls = [u for u, _, _ in build.candidates("Bullpadel Vertex 05", listing)]
    assert urls == ["u1", "u2"]


def zdp_page(name="Pala Dunlop Galactica Pro 2025", brand="Dunlop Padel", stock="InStock", **info):
    specs = {
        "Forma": "Redonda",
        "Nivel": "Avanzado",
        "Juego": "Control",
        "Peso": "360-375 gr.",
        "Jugador": "Hombre",
        "Núcleo": "Eva",
        "Tacto": "Duro, Medio",
        "Material Principal": "Carbono",
        **info,
    }
    rows = "".join(
        f'<span class="info"><span class="info-name">{k}: </span>'
        f'<span class="info-value">{v}</span></span>'
        for k, v in specs.items()
    )
    ld = (
        '<script type="application/ld+json">{"@type":"Product",'
        f'"name":"{name}","brand":{{"@type":"Brand","name":"{brand}"}},'
        '"offers":{"@type":"Offer","price":"94.95",'
        f'"availability":"https://schema.org/{stock}"}}}}</script>'
    )
    return ld + f'<section class="product-features">{rows}</section>'


def test_parse_zdp_racket_maps_specs_and_brand(monkeypatch):
    monkeypatch.setitem(build.KNOWN_BRANDS, "dunlop", "Dunlop")
    racket = build.parse_zdp_racket("https://z/1", zdp_page(), 3)
    assert (racket.brand, racket.model) == ("Dunlop", "Galactica Pro 2025")
    assert racket.shape == Shape.ROUND
    assert racket.play_style == PlayStyle.CONTROL
    assert racket.balance == Balance.LOW  # round + control
    assert racket.hardness == Hardness.MEDIUM  # "Duro, Medio" is a range
    assert racket.levels == (Level.ADVANCED, Level.PRO)
    assert (racket.core, racket.face, racket.weight) == ("EVA", "carbon", "360-375 g")
    assert racket.offers[0].store == "zonadepadel" and racket.offers[0].price == 94.95


def test_parse_zdp_racket_derives_balance_and_audience():
    racket = build.parse_zdp_racket(
        "https://z/2",
        zdp_page(Forma="Diamante", Juego="Polivalente, Potencia", Tacto="Duro", Jugador="Mujer"),
        0,
    )
    assert racket.balance == Balance.HIGH
    assert racket.play_style == PlayStyle.ALL_ROUND
    assert racket.hardness == Hardness.HARD
    assert racket.audience == Audience.WOMEN


@pytest.mark.parametrize(
    "kwargs",
    [{"Jugador": "Niño"}, {"Forma": ""}, {"Tacto": ""}, {"Nivel": ""}, {"stock": "OutOfStock"}],
)
def test_parse_zdp_racket_rejects_kids_incomplete_or_sold_out(kwargs):
    assert build.parse_zdp_racket("https://z/3", zdp_page(**kwargs), 0) is None


def test_canonical_brand(monkeypatch):
    monkeypatch.setitem(build.KNOWN_BRANDS, "head", "Head")
    assert build.canonical_brand("Head Padel") == "Head"
    assert build.canonical_brand("Nb") == "Enebe"
    assert build.canonical_brand("Royal Padel") == "Royal Padel"  # the brand's real name


def test_same_as_known_ignores_a_year_only_one_name_states():
    from conftest import make_racket

    def racket(model):
        r = make_racket("x", Shape.DIAMOND, Balance.HIGH, Hardness.HARD, (Level.PRO,),
                        PlayStyle.POWER, brand="Bullpadel")  # fmt: skip
        r.model = model
        return r

    known = [racket("Vertex 04"), racket("Curva Soft 2026"), racket("Metheora+")]
    assert build._same_as_known(racket("Vertex 04 2025"), known)
    assert build._same_as_known(racket("Metheora + 2027"), known)
    assert not build._same_as_known(racket("Curva Soft 2027"), known)  # another season
    assert not build._same_as_known(racket("Vertex 05 2025"), known)

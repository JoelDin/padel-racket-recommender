import pytest

from padel_recommender.naming import family_key, match_score, pretty_model, tokens


def test_pretty_model_translates_spanish_words():
    assert pretty_model("VERTEX 04 25 MUJER NEGRO") == "Vertex 04 25 Woman Black"
    assert pretty_model("GAME CTR GRIS OSCURO") == "Game CTR Grey Dark"


def test_tokens_normalise_years_and_drop_codes():
    assert tokens("Pala Bullpadel Vertex 04 2025") == ["bullpadel", "vertex", "04", "25"]
    assert tokens("bullpadel-vertex-04-25-113772-p") == ["bullpadel", "vertex", "04", "25"]


@pytest.mark.parametrize(
    "candidate",
    [
        "Bullpadel Vertex 04 2025",
        "bullpadel-vertex-04-25-113772-p",
        "Pala Bullpadel Vertex 04 25",
    ],
)
def test_same_racket_matches(candidate):
    assert match_score("Bullpadel Vertex 04 25", candidate) >= 0.75


@pytest.mark.parametrize(
    "candidate",
    [
        "Bullpadel Vertex 04 2026",  # other season
        "Bullpadel Vertex 04 25 Woman",  # variant
        "pack-bullpadel-vertex-04-25-paletero",  # pack
        "Llavero Bullpadel Vertex 04 2025",  # accessory
        "Bullpadel Vertex 04 Comfort 2025",  # variant
        "Bullpadel Vertex 05 2025",  # other model
        "Bullpadel Vertex 04",  # no season given
    ],
)
def test_different_products_do_not_match(candidate):
    assert match_score("Bullpadel Vertex 04 25", candidate) == 0.0


def test_family_key_groups_variants():
    assert family_key("Bullpadel", "Vertex 04 25 Woman") == family_key("Bullpadel", "Vertex 04")

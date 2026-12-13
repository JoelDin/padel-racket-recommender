from conftest import make_racket

from padel_recommender.explain import explain, find_rackets, profile_answers
from padel_recommender.models import Balance, Hardness, Level, PlayStyle, Shape, UserProfile
from padel_recommender.questionnaire import build_profile
from padel_recommender.recommender import recommend, score_breakdown, score_racket


def test_find_rackets_by_words_then_fuzzy(catalog):
    assert [r.id for r in find_rackets(catalog, "power hard")] == ["power-hard"]
    assert find_rackets(catalog, "soft round")[0].id == "soft-round"  # fewest extra words first
    assert find_rackets(catalog, "Beta Pwer Hard")[0].id == "power-hard"  # typo: closest name
    assert find_rackets(catalog, "") == []


def test_breakdown_matches_score(catalog):
    profile = UserProfile(level=Level.ADVANCED, play_style=PlayStyle.CONTROL)
    for racket in catalog:
        lost = sum(score_breakdown(racket, profile).values())
        assert abs(100 - lost - score_racket(racket, profile).score) < 0.1


def test_explain_racket_outside_the_top(catalog):
    profile = UserProfile(level=Level.BEGINNER, play_style=PlayStyle.CONTROL)
    exp = explain(catalog, profile, "power hard")
    assert not exp.in_top and exp.rank > 3
    assert "ranks #" in exp.verdict
    labels = [label for label, _, _ in exp.gaps]
    assert labels[0] in ("Level", "Play style")  # biggest losses first
    assert exp.changes["play_style"] == "power"
    assert exp.ideal_rank == 1
    # The suggested answers really put it first.
    recs, _ = recommend(catalog, build_profile(exp.ideal_answers))
    assert recs[0].racket.id == "power-hard"


def test_explain_racket_in_the_top(catalog):
    profile = UserProfile(level=Level.ADVANCED, play_style=PlayStyle.POWER)
    top = recommend(catalog, profile)[0][0].racket
    exp = explain(catalog, profile, top.model)
    assert exp.in_top and exp.changes == {}
    assert "top 3 (#1)" in exp.verdict


def test_explain_sold_out(catalog):
    profile = UserProfile(level=Level.ADVANCED, play_style=PlayStyle.POWER)
    assert "sold out" in explain(catalog, profile, "power soldout").verdict


def test_explain_over_budget(catalog):
    cheap = [
        make_racket(f"cheap-{name}", Shape.DIAMOND, Balance.HIGH, Hardness.HARD,
                    (Level.ADVANCED,), PlayStyle.POWER, 60, brand=name)
        for name in ("Uno", "Dos", "Tres")
    ]  # fmt: skip
    profile = UserProfile(level=Level.ADVANCED, play_style=PlayStyle.POWER, budget=100)
    exp = explain(catalog + cheap, profile, "power hard")
    assert exp.rank is None and "above your budget of 100 EUR" in exp.verdict


def test_explain_unknown_racket(catalog):
    assert explain(catalog, UserProfile(), "zzzz qqqq") is None


def test_profile_answers_round_trip():
    answers = {
        "level": "pro",
        "play_style": "power",
        "hardness": "hard",
        "budget": "220",
        "women_models": "no",
        "brands": "nox,head",
    }
    profile = build_profile(answers)
    assert build_profile(profile_answers(profile)) == profile

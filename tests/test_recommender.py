from padel_recommender.models import Audience, Balance, Hardness, Level, PlayStyle, UserProfile
from padel_recommender.recommender import describe, recommend, score_racket


def ids(recs):
    return [r.racket.id for r in recs]


def test_beginner_defender_gets_soft_round_racket(catalog):
    profile = UserProfile(level=Level.BEGINNER, play_style=PlayStyle.CONTROL)
    recs, _ = recommend(catalog, profile)
    assert recs[0].racket.id == "soft-round"
    assert recs[0].score > 90


def test_advanced_attacker_gets_power_racket(catalog):
    profile = UserProfile(level=Level.ADVANCED, play_style=PlayStyle.POWER, hardness=Hardness.HARD)
    recs, _ = recommend(catalog, profile)
    assert recs[0].racket.id == "power-hard"


def test_top_three_are_distinct_families(catalog):
    profile = UserProfile(level=Level.BEGINNER, play_style=PlayStyle.CONTROL)
    recs, _ = recommend(catalog, profile)
    families = [r.racket.family for r in recs]
    assert len(recs) == 3
    assert len(set(families)) == 3
    assert "soft-round-w" not in ids(recs)  # same family as soft-round


def test_out_of_stock_rackets_are_skipped(catalog):
    profile = UserProfile(level=Level.PRO, play_style=PlayStyle.POWER)
    recs, _ = recommend(catalog, profile, top_n=10)
    assert "power-soldout" not in ids(recs)


def test_budget_is_respected(catalog):
    profile = UserProfile(level=Level.ADVANCED, play_style=PlayStyle.POWER, budget=200)
    recs, notes = recommend(catalog, profile)
    assert all(r.racket.best_price <= 200 for r in recs)
    assert not notes


def test_tight_budget_relaxes_with_note(catalog):
    profile = UserProfile(level=Level.ADVANCED, play_style=PlayStyle.POWER, budget=60)
    recs, notes = recommend(catalog, profile)
    assert len(recs) == 3
    assert notes


def test_arm_issues_penalise_hard_rackets(catalog):
    profile = UserProfile(level=Level.ADVANCED, play_style=PlayStyle.POWER)
    hard = next(r for r in catalog if r.id == "power-hard")
    without = score_racket(hard, profile).score
    with_pain = score_racket(hard, UserProfile(**{**profile.__dict__, "arm_issues": True})).score
    assert with_pain < without
    assert score_racket(hard, UserProfile(**{**profile.__dict__, "arm_issues": True})).warnings


def test_women_preference(catalog):
    exclude = UserProfile(level=Level.BEGINNER, play_style=PlayStyle.CONTROL, women_models=False)
    assert all(r.racket.audience != Audience.WOMEN for r in recommend(catalog, exclude, 10)[0])
    prefer = UserProfile(level=Level.BEGINNER, play_style=PlayStyle.CONTROL, women_models=True)
    assert recommend(catalog, prefer)[0][0].racket.id == "soft-round-w"


def test_brand_preference_boosts(catalog):
    profile = UserProfile(
        level=Level.INTERMEDIATE, play_style=PlayStyle.ALL_ROUND, brands=("delta",)
    )
    recs, _ = recommend(catalog, profile)
    assert recs[0].racket.brand == "Delta"


def test_reasons_and_scores_are_sane(catalog):
    profile = UserProfile(
        level=Level.INTERMEDIATE,
        play_style=PlayStyle.ALL_ROUND,
        balance=Balance.MEDIUM,
        hardness=Hardness.MEDIUM,
        sweet_spot="medium",
    )
    for rec in recommend(catalog, profile, top_n=10)[0]:
        assert 0 <= rec.score <= 100
    top = recommend(catalog, profile)[0][0]
    assert top.reasons


def test_describe_mentions_specs(catalog):
    text = describe(catalog[0])
    assert "round" in text and "soft" in text and "beginners" in text

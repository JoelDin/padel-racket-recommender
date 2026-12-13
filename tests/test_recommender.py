import copy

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


def _clones(catalog, brand, n, **kw):
    from conftest import make_racket

    from padel_recommender.models import Shape

    return [
        make_racket(f"line{i}-{brand.lower()}", Shape.ROUND, Balance.LOW, Hardness.SOFT,
                    (Level.BEGINNER, Level.INTERMEDIATE), PlayStyle.CONTROL, 60 + i,
                    brand=brand, **kw)
        for i in range(n)
    ]  # fmt: skip


def test_at_most_two_rackets_per_brand_unless_preferred(catalog):
    rackets = _clones(catalog, "Mono", 5) + catalog
    profile = UserProfile(level=Level.BEGINNER, play_style=PlayStyle.CONTROL)
    brands = [r.racket.brand for r in recommend(rackets, profile)[0]]
    assert brands.count("Mono") == 2
    fan = UserProfile(level=Level.BEGINNER, play_style=PlayStyle.CONTROL, brands=("mono",))
    assert [r.racket.brand for r in recommend(rackets, fan)[0]] == ["Mono"] * 3


def test_brand_cap_is_relaxed_when_nothing_else_fits(catalog):
    rackets = _clones(catalog, "Mono", 4)
    profile = UserProfile(level=Level.BEGINNER, play_style=PlayStyle.CONTROL)
    assert len(recommend(rackets, profile)[0]) == 3


def test_all_level_rackets_rank_below_specialised_ones_for_advanced_players(catalog):
    from conftest import make_racket

    from padel_recommender.models import Shape

    every = make_racket("every-level", Shape.DIAMOND, Balance.HIGH, Hardness.HARD,
                        tuple(Level), PlayStyle.POWER)  # fmt: skip
    expert = next(r for r in catalog if r.id == "power-hard")
    profile = UserProfile(level=Level.ADVANCED, play_style=PlayStyle.POWER)
    assert score_racket(expert, profile).score > score_racket(every, profile).score


def test_women_models_rank_after_unisex_when_indifferent(catalog):
    profile = UserProfile(level=Level.BEGINNER, play_style=PlayStyle.CONTROL)
    unisex = next(r for r in catalog if r.id == "soft-round")
    women = next(r for r in catalog if r.id == "soft-round-w")
    unisex.popularity, women.popularity = 0.0, 1.0  # popularity alone must not flip it
    assert score_racket(unisex, profile).score > score_racket(women, profile).score


def test_budget_relaxes_when_only_one_model_line_fits(catalog):
    cheap = _clones(catalog, "Cheap", 1)[0]
    variants = []
    for colour in ("red", "blue", "green"):
        clone = copy.deepcopy(cheap)
        clone.id, clone.model = f"cheap-{colour}", f"Line0 {colour.title()}"
        variants.append(clone)
    profile = UserProfile(level=Level.BEGINNER, play_style=PlayStyle.CONTROL, budget=70)
    recs, notes = recommend(variants + catalog, profile)
    assert len(recs) == 3 and notes


def test_scores_do_not_depend_on_float_summation_order(catalog):
    """Scores use math.fsum, so they match on every Python version (sum() changed in 3.12)."""
    import math

    from padel_recommender.recommender import _active_criteria

    profile = UserProfile(level=Level.ADVANCED, play_style=PlayStyle.POWER, arm_issues=True)
    for racket in catalog:
        active = list(_active_criteria(racket, profile).values())
        total = math.fsum(c.weight for c in active)
        terms = [c.weight * c.score for c in active]
        expected = round(100.0 * math.fsum(reversed(terms)) / total, 1)
        assert score_racket(racket, profile).score == expected

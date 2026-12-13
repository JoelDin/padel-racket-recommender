"""Scoring engine: rank rackets for a given player profile.

Each racket gets a weighted score in [0, 100] built from independent criteria
(level, play style, sweet spot, hardness, balance, arm comfort, brand...).
Criteria the player has no preference on are either inferred from the rest of
the profile (e.g. beginners get forgiving rackets) or left out of the weighting.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from padel_recommender.models import (
    SCALE,
    Audience,
    Balance,
    Hardness,
    Level,
    PlayStyle,
    Racket,
    Recommendation,
    Shape,
    UserProfile,
)

WEIGHTS = {
    "level": 24.0,
    "style": 24.0,
    "sweet_spot": 14.0,
    "hardness": 14.0,
    "balance": 10.0,
    "arm": 12.0,
    "audience": 6.0,
    "brand": 8.0,
    "popularity": 4.0,
}

SWEET_SPOT_ORDER = {"large": 0, "medium": 1, "small": 2}
STYLE_TO_BALANCE = {
    PlayStyle.CONTROL: Balance.LOW,
    PlayStyle.ALL_ROUND: Balance.MEDIUM,
    PlayStyle.POWER: Balance.HIGH,
}
STYLE_TO_SWEET_SPOT = {
    PlayStyle.CONTROL: "large",
    PlayStyle.ALL_ROUND: "medium",
    PlayStyle.POWER: "small",
}

SHAPE_TEXT = {
    Shape.ROUND: "a round shape and a large, forgiving sweet spot",
    Shape.TEARDROP: "a teardrop shape that balances power and control",
    Shape.HYBRID: "a hybrid shape that blends control and power",
    Shape.DIAMOND: "a diamond shape that puts the sweet spot high for maximum power",
}
BALANCE_TEXT = {
    Balance.LOW: "Its low balance keeps it light and quick in the hand",
    Balance.MEDIUM: "Its medium balance feels stable without tiring the arm",
    Balance.HIGH: "Its head-heavy balance adds weight behind every smash",
}
HARDNESS_TEXT = {
    Hardness.SOFT: "its soft feel gives easy ball exit and is kind to the arm",
    Hardness.MEDIUM: "its medium feel mixes touch and punch",
    Hardness.HARD: "its hard feel gives precision and power on full swings",
}
STYLE_TEXT = {
    PlayStyle.CONTROL: "control-oriented",
    PlayStyle.ALL_ROUND: "all-round",
    PlayStyle.POWER: "power-oriented",
}
LEVEL_TEXT = {
    Level.BEGINNER: "beginners",
    Level.INTERMEDIATE: "intermediate players",
    Level.ADVANCED: "advanced players",
    Level.PRO: "competition players",
}


@dataclass
class _Criterion:
    weight: float
    score: float  # 0..1
    reason: str = ""
    warning: str = ""


def _distance_score(a: int, b: int, near: float = 0.45) -> float:
    return {0: 1.0, 1: near}.get(abs(a - b), 0.0)


def _level_criterion(racket: Racket, profile: UserProfile) -> _Criterion:
    want = profile.level
    if want in racket.levels:
        score = 1.0
        # Rackets sold "for every level" are less specialised: good, not ideal.
        if want.rank >= Level.ADVANCED.rank and Level.BEGINNER in racket.levels:
            score = 0.75
        elif want == Level.BEGINNER and Level.PRO in racket.levels:
            score = 0.9
        reason = f"Designed for {LEVEL_TEXT[want]} like you." if score == 1.0 else ""
        return _Criterion(WEIGHTS["level"], score, reason)
    gaps = [lv.rank - want.rank for lv in racket.levels]
    gap = min(gaps, key=abs) if gaps else 3
    if gap > 0:  # racket aimed at a higher level: demanding
        score = {1: 0.45, 2: 0.1}.get(gap, 0.0)
        return _Criterion(
            WEIGHTS["level"],
            score,
            warning="Aimed at a higher level than yours: it will be more demanding.",
        )
    score = {-1: 0.55, -2: 0.2}.get(gap, 0.0)
    return _Criterion(
        WEIGHTS["level"],
        score,
        warning="Aimed at a lower level: you may outgrow it soon.",
    )


def _style_criterion(racket: Racket, profile: UserProfile) -> _Criterion:
    score = _distance_score(SCALE[racket.play_style], SCALE[profile.play_style])
    reason = ""
    if score == 1.0:
        reason = {
            PlayStyle.CONTROL: "Built for control: placement, lobs and a solid defensive game.",
            PlayStyle.ALL_ROUND: "All-round racket: equally comfortable defending and attacking.",
            PlayStyle.POWER: "Built for power: it rewards aggressive net play and smashes.",
        }[racket.play_style]
    return _Criterion(WEIGHTS["style"], score, reason)


def _sweet_spot_criterion(racket: Racket, profile: UserProfile) -> _Criterion | None:
    explicit = profile.sweet_spot is not None
    wanted = profile.sweet_spot
    if wanted is None:
        wanted = "large" if profile.level == Level.BEGINNER else None
    if wanted is None:
        return None
    score = _distance_score(SWEET_SPOT_ORDER[racket.sweet_spot], SWEET_SPOT_ORDER[wanted], 0.5)
    reason = ""
    if score == 1.0 and explicit:
        spot = racket.sweet_spot.capitalize()
        reason = f"{spot} sweet spot ({racket.shape.value} shape), as you asked."
    elif score == 1.0:
        reason = "Large sweet spot that forgives off-centre hits while you learn."
    weight = WEIGHTS["sweet_spot"] if explicit else WEIGHTS["sweet_spot"] * 0.7
    return _Criterion(weight, score, reason)


def _hardness_criterion(racket: Racket, profile: UserProfile) -> _Criterion | None:
    wanted = profile.hardness
    explicit = wanted is not None
    if wanted is None and profile.level == Level.BEGINNER:
        wanted = Hardness.SOFT
    if wanted is None:
        return None
    score = _distance_score(SCALE[racket.hardness], SCALE[wanted], 0.5)
    reason = ""
    if score == 1.0 and explicit:
        reason = f"{racket.hardness.value.capitalize()} feel, matching your preference."
    weight = WEIGHTS["hardness"] if explicit else WEIGHTS["hardness"] * 0.6
    return _Criterion(weight, score, reason)


def _balance_criterion(racket: Racket, profile: UserProfile) -> _Criterion:
    explicit = profile.balance is not None
    wanted = profile.balance or STYLE_TO_BALANCE[profile.play_style]
    score = _distance_score(SCALE[racket.balance], SCALE[wanted], 0.5)
    reason = ""
    if score == 1.0 and explicit:
        reason = f"{racket.balance.value.capitalize()} balance, just how you like it."
    weight = WEIGHTS["balance"] if explicit else WEIGHTS["balance"] * 0.6
    return _Criterion(weight, score, reason)


def _arm_criterion(racket: Racket, profile: UserProfile) -> _Criterion | None:
    if not profile.arm_issues:
        return None
    score = {Hardness.SOFT: 1.0, Hardness.MEDIUM: 0.6, Hardness.HARD: 0.0}[racket.hardness]
    if racket.balance == Balance.HIGH:
        score *= 0.6
    reason = warning = ""
    if score >= 0.6:
        reason = "Arm-friendly: soft feel and a balance that limits vibrations to the elbow."
    else:
        warning = "Firm or head-heavy: not ideal if you have elbow or shoulder pain."
    return _Criterion(WEIGHTS["arm"], score, reason, warning)


def _audience_criterion(racket: Racket, profile: UserProfile) -> _Criterion | None:
    if profile.women_models:
        # An explicit preference: strong enough for women's models to win.
        score = 1.0 if racket.audience == Audience.WOMEN else 0.0
        reason = "Women's version: lighter and easier to swing." if score == 1.0 else ""
        return _Criterion(WEIGHTS["audience"] * 3, score, reason)
    if profile.women_models is None and racket.audience == Audience.WOMEN:
        # Indifferent players get unisex models first, women's ones still qualify.
        return _Criterion(WEIGHTS["audience"], 0.0)
    return None


def _brand_criterion(racket: Racket, profile: UserProfile) -> _Criterion | None:
    if not profile.brands:
        return None
    hit = racket.brand.lower() in profile.brands
    return _Criterion(
        WEIGHTS["brand"],
        1.0 if hit else 0.0,
        f"From {racket.brand}, one of your preferred brands." if hit else "",
    )


def _popularity_criterion(racket: Racket, _profile: UserProfile) -> _Criterion:
    reason = ""
    if racket.popularity >= 0.9:
        reason = "One of the rackets the shops feature most."
    return _Criterion(WEIGHTS["popularity"], racket.popularity, reason)


_CRITERIA = {
    "level": _level_criterion,
    "style": _style_criterion,
    "sweet_spot": _sweet_spot_criterion,
    "hardness": _hardness_criterion,
    "balance": _balance_criterion,
    "arm": _arm_criterion,
    "audience": _audience_criterion,
    "brand": _brand_criterion,
    "popularity": _popularity_criterion,
}


def _active_criteria(racket: Racket, profile: UserProfile) -> dict[str, _Criterion]:
    found = {key: fn(racket, profile) for key, fn in _CRITERIA.items()}
    return {key: c for key, c in found.items() if c is not None}


def score_breakdown(racket: Racket, profile: UserProfile) -> dict[str, float]:
    """Points (out of 100) the racket loses on each criterion that counts for this player."""
    active = _active_criteria(racket, profile)
    total_weight = math.fsum(c.weight for c in active.values())
    return {key: 100.0 * c.weight * (1 - c.score) / total_weight for key, c in active.items()}


def score_racket(racket: Racket, profile: UserProfile) -> Recommendation:
    active = list(_active_criteria(racket, profile).values())
    # math.fsum is exactly rounded, so scores are identical on every Python version
    # (sum() of floats became more precise in Python 3.12).
    total_weight = math.fsum(c.weight for c in active)
    score = 100.0 * math.fsum(c.weight * c.score for c in active) / total_weight
    ranked = sorted(active, key=lambda c: -c.weight)
    reasons = [c.reason for c in ranked if c.reason and c.score > 0.9]
    warnings = [c.warning for c in active if c.warning and c.score < 0.6]
    return Recommendation(racket=racket, score=round(score, 1), reasons=reasons, warnings=warnings)


def _eligible(racket: Racket, profile: UserProfile, budget: float | None) -> bool:
    if profile.women_models is False and racket.audience == Audience.WOMEN:
        return False
    if not any(o.in_stock for o in racket.offers):
        return False
    price = racket.best_price
    return not (budget is not None and (price is None or price > budget))


def recommend(
    rackets: list[Racket], profile: UserProfile, top_n: int = 3
) -> tuple[list[Recommendation], list[str]]:
    """Return the ``top_n`` best rackets (one per model line) and global notes."""
    scored, notes = rank_rackets(rackets, profile, top_n)
    return _diverse_picks(scored, profile, top_n), notes


def rank_rackets(
    rackets: list[Racket], profile: UserProfile, top_n: int = 3
) -> tuple[list[Recommendation], list[str]]:
    """Every eligible racket scored and sorted, best first, and global notes.

    The budget is relaxed (+25%, then removed) when fewer than ``top_n`` model
    lines fit in it.
    """
    notes: list[str] = []

    def enough(pool: list[Racket]) -> bool:
        return len({r.family for r in pool}) >= top_n

    pool = [r for r in rackets if _eligible(r, profile, profile.budget)]
    if not enough(pool) and profile.budget is not None:
        notes.append(
            f"Few rackets fit a {profile.budget:.0f} EUR budget, "
            "so some slightly more expensive options are included."
        )
        pool = [r for r in rackets if _eligible(r, profile, profile.budget * 1.25)]
        if not enough(pool):
            pool = [r for r in rackets if _eligible(r, profile, None)]

    scored = [score_racket(r, profile) for r in pool]
    # Highest score first. On ties, unisex models win unless women's models were
    # requested, then the cheaper racket.
    scored.sort(
        key=lambda rec: (
            -rec.score,
            (rec.racket.audience == Audience.WOMEN) != bool(profile.women_models),
            -len({o.store for o in rec.racket.offers if o.in_stock}),
            rec.racket.best_price or 1e9,
        )
    )
    return scored, notes


def _diverse_picks(
    scored: list[Recommendation], profile: UserProfile, top_n: int, max_per_brand: int = 2
) -> list[Recommendation]:
    """Best rackets with one per model line and, unless asked for, at most two per brand."""
    picks: list[Recommendation] = []
    families: set[str] = set()
    for brand_cap in (max_per_brand, top_n):  # relax the brand cap if it leaves gaps
        for rec in scored:
            racket = rec.racket
            brand_count = sum(p.racket.brand == racket.brand for p in picks)
            preferred = racket.brand.lower() in profile.brands
            if racket.family in families or (brand_count >= brand_cap and not preferred):
                continue
            families.add(racket.family)
            picks.append(rec)
            if len(picks) == top_n:
                return sorted(picks, key=scored.index)
    return sorted(picks, key=scored.index)


def _article(word: str) -> str:
    return "an" if word[:1].lower() in "aeiou" else "a"


def describe(racket: Racket) -> str:
    """Short English description built from the racket's specs."""
    levels = sorted(racket.levels, key=lambda lv: lv.rank)
    if len(levels) == 1:
        level_text = LEVEL_TEXT[levels[0]]
    else:
        level_text = f"{LEVEL_TEXT[levels[0]]} to {LEVEL_TEXT[levels[-1]]}"
    sentences = [
        f"{STYLE_TEXT[racket.play_style].capitalize()} racket with {SHAPE_TEXT[racket.shape]}.",
        f"{BALANCE_TEXT[racket.balance]}, and {HARDNESS_TEXT[racket.hardness]}.",
    ]
    materials = []
    if racket.core:
        materials.append(f"{_article(racket.core)} {racket.core} core")
    if racket.face:
        materials.append(f"{racket.face} faces")
    if materials:
        sentences.append(f"Built with {' and '.join(materials)}.")
    sentences.append(f"Aimed at {level_text}.")
    if racket.audience == Audience.WOMEN:
        sentences.append("Women's version, usually a little lighter.")
    return " ".join(sentences)

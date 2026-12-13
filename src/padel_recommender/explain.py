"""Explain why a given racket is (or isn't) in a player's top picks.

``explain(rackets, profile, "nox ml10")`` finds the racket by name, shows where
it ranks for this player, which answers cost it points, and which answers
would make it a perfect match.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field, replace

from padel_recommender.models import Audience, Hardness, Level, Racket, UserProfile
from padel_recommender.naming import tokens
from padel_recommender.recommender import (
    LEVEL_TEXT,
    STYLE_TO_BALANCE,
    _level_criterion,
    rank_rackets,
    recommend,
    score_breakdown,
    score_racket,
)

CRITERION_LABELS = {
    "level": "Level",
    "style": "Play style",
    "sweet_spot": "Sweet spot",
    "hardness": "Feel",
    "balance": "Balance",
    "arm": "Arm comfort",
    "audience": "Women's model",
    "brand": "Brand",
    "popularity": "Popularity",
}


@dataclass
class Explanation:
    racket: Racket
    score: float
    rank: int | None  # 1 = best racket for this player; None when it can't be recommended
    in_top: bool
    verdict: str  # one sentence: is it recommended, and if not, why
    gaps: list[tuple[str, str, float]] = field(default_factory=list)  # label, detail, points
    ideal_answers: dict[str, str] = field(default_factory=dict)  # every answer
    changes: dict[str, str] = field(default_factory=dict)  # only the ones to change
    ideal_rank: int | None = None  # rank with the ideal answers (other answers unchanged)
    others: list[Racket] = field(default_factory=list)  # other rackets matching the query


def find_rackets(rackets: list[Racket], query: str) -> list[Racket]:
    """Rackets whose name contains every word of ``query``; closest names otherwise."""
    wanted = set(tokens(query))
    if not wanted:
        return []
    named = [(r, tokens(f"{r.brand} {r.model}")) for r in rackets]
    hits = [(r, toks) for r, toks in named if wanted <= set(toks)]
    if hits:
        hits.sort(key=lambda h: (len(h[1]) - len(wanted), -h[0].popularity))
        return [r for r, _ in hits]
    by_name = {f"{r.brand} {r.model}".lower(): r for r in rackets}
    close = difflib.get_close_matches(query.lower(), list(by_name), n=5, cutoff=0.5)
    return [by_name[name] for name in close]


def _levels(racket: Racket) -> str:
    names = [LEVEL_TEXT[lv] for lv in racket.levels]
    return names[0] if len(names) == 1 else f"{names[0]} to {names[-1]}"


def _gap_detail(key: str, racket: Racket, profile: UserProfile) -> str:
    """What the racket is vs. what the player asked for (or was assumed to want)."""
    if key == "level":
        if profile.level in racket.levels:
            return f"made for {_levels(racket)}, less specialised for {profile.level.value} players"
        return f"made for {_levels(racket)}; you are {profile.level.value}"
    if key == "style":
        return f"{racket.play_style.value} racket; you play {profile.play_style.value}"
    if key == "sweet_spot":
        wanted = profile.sweet_spot or "large"
        how = "you asked for" if profile.sweet_spot else "beginners do best with"
        return f"{racket.sweet_spot} sweet spot ({racket.shape.value}); {how} {wanted}"
    if key == "hardness":
        wanted = profile.hardness or Hardness.SOFT
        how = "you asked for" if profile.hardness else "beginners do best with"
        return f"{racket.hardness.value} feel; {how} {wanted.value}"
    if key == "balance":
        wanted = profile.balance or STYLE_TO_BALANCE[profile.play_style]
        how = "you asked for" if profile.balance else f"{profile.play_style.value} players suit"
        return f"{racket.balance.value} balance; {how} {wanted.value}"
    if key == "arm":
        return f"{racket.hardness.value} feel and {racket.balance.value} balance, with arm pain"
    if key == "audience":
        if profile.women_models:
            return "unisex model; you asked for women's models"
        return "women's model; unisex models rank first unless you ask for women's ones"
    if key == "brand":
        return f"{racket.brand} is not one of your brands"
    return "not among the shop's best sellers"


def _ideal_profile(racket: Racket, profile: UserProfile, with_brand: bool) -> UserProfile:
    """The player's profile with the racket-related answers set to match this racket."""

    def level_fit(level: Level) -> float:
        return _level_criterion(racket, replace(profile, level=level)).score

    level = profile.level
    if level_fit(level) < 1:  # keep the player's level when the racket is made for it
        level = max(reversed(racket.levels), key=level_fit)
    brands = profile.brands
    if with_brand and racket.brand.lower() not in brands:
        brands = (*brands, racket.brand.lower())
    return replace(
        profile,
        level=level,
        play_style=racket.play_style,
        sweet_spot=racket.sweet_spot,
        hardness=racket.hardness,
        balance=racket.balance,
        arm_issues=profile.arm_issues and racket.hardness == Hardness.SOFT,
        women_models=True if racket.audience == Audience.WOMEN else profile.women_models,
        brands=brands,
    )


def profile_answers(profile: UserProfile) -> dict[str, str]:
    """The questionnaire answers that produce ``profile`` (inverse of build_profile)."""
    women = {None: "any", True: "yes", False: "no"}[profile.women_models]
    return {
        "level": profile.level.value,
        "play_style": profile.play_style.value,
        "sweet_spot": profile.sweet_spot or "any",
        "hardness": profile.hardness.value if profile.hardness else "any",
        "balance": profile.balance.value if profile.balance else "any",
        "arm_issues": "yes" if profile.arm_issues else "no",
        "women_models": women,
        "budget": f"{profile.budget:.0f}" if profile.budget else "any",
        "brands": ",".join(profile.brands),
    }


def _position(racket: Racket, rackets: list[Racket], profile: UserProfile, top_n: int):
    """(rank among eligible rackets or None, in the top picks?, the top picks)."""
    scored, _ = rank_rackets(rackets, profile, top_n)
    picks = [rec.racket for rec in recommend(rackets, profile, top_n)[0]]
    ids = [rec.racket.id for rec in scored]
    rank = ids.index(racket.id) + 1 if racket.id in ids else None
    return rank, racket.id in {r.id for r in picks}, picks, scored


def explain(
    rackets: list[Racket], profile: UserProfile, query: str, top_n: int = 3
) -> Explanation | None:
    """Explain how the racket best matching ``query`` fits ``profile``; None if not found."""
    found = find_rackets(rackets, query)
    if not found:
        return None
    racket = found[0]
    rec = score_racket(racket, profile)
    rank, in_top, picks, scored = _position(racket, rackets, profile, top_n)
    pick_ids = [p.id for p in picks]

    if in_top:
        verdict = f"It is in your top {top_n} (#{pick_ids.index(racket.id) + 1})."
    elif not any(o.in_stock for o in racket.offers):
        verdict = "It is sold out in every shop we check, so it can't be recommended."
    elif rank is None and profile.women_models is False and racket.audience == Audience.WOMEN:
        verdict = "It is a women's model and you answered no to women's models."
    elif rank is None:
        price = racket.best_price or 0
        verdict = f"It costs {price:.2f} EUR, above your budget of {profile.budget:.0f} EUR."
    else:
        same_line = next((p for p in picks if p.family == racket.family), None)
        same_brand = [p for p in picks if p.brand == racket.brand]
        good_enough = scored[rank - 1].score >= scored[min(top_n, len(scored)) - 1].score
        if same_line is not None and good_enough:
            verdict = (
                f"A racket of the same line, {same_line.name}, already takes its place "
                "(only one per line is shown)."
            )
        elif len(same_brand) >= 2 and good_enough:
            verdict = (
                f"It scores high enough, but there are already two {racket.brand} rackets "
                "in your top (add the brand to your favourites to allow more)."
            )
        else:
            worst = min(score_racket(p, profile).score for p in picks)
            verdict = (
                f"It ranks #{rank} for your answers: it scores {rec.score:.0f}% "
                f"and your top {top_n} starts at {worst:.0f}%."
            )

    gaps = [
        (CRITERION_LABELS[key], _gap_detail(key, racket, profile), points)
        for key, points in sorted(score_breakdown(racket, profile).items(), key=lambda kv: -kv[1])
        if points >= 0.5
    ]
    ideal = _ideal_profile(racket, profile, with_brand=False)
    ideal_rank, ideal_in_top, ideal_picks, _ = _position(racket, rackets, ideal, top_n)
    if not ideal_in_top:  # also marking the brand as a favourite may be what it takes
        with_brand = _ideal_profile(racket, profile, with_brand=True)
        attempt = _position(racket, rackets, with_brand, top_n)
        if attempt[1]:
            ideal, (ideal_rank, ideal_in_top, ideal_picks, _) = with_brand, attempt
    if ideal_in_top:
        ideal_rank = [p.id for p in ideal_picks].index(racket.id) + 1
    current, wanted = profile_answers(profile), profile_answers(ideal)
    return Explanation(
        racket=racket,
        score=rec.score,
        rank=rank,
        in_top=in_top,
        verdict=verdict,
        gaps=gaps,
        ideal_answers=wanted,
        changes={} if in_top else {k: v for k, v in wanted.items() if current[k] != v},
        ideal_rank=ideal_rank,
        others=found[1:6],
    )

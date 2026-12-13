"""The questions asked to the player, as plain data.

Any front-end (the terminal UI today, a GUI later) can render ``QUESTIONS`` and
turn the answers into a :class:`UserProfile` with :func:`build_profile`.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from padel_recommender.models import Balance, Hardness, Level, PlayStyle, UserProfile


@dataclass(frozen=True)
class Option:
    key: str
    label: str
    hint: str = ""


@dataclass(frozen=True)
class Question:
    id: str
    prompt: str
    options: tuple[Option, ...] = ()
    default: str = ""
    help: str = ""
    free_text: bool = False  # answered with free text instead of options
    extra: dict = field(default_factory=dict)

    def option(self, key: str) -> Option | None:
        return next((o for o in self.options if o.key == key), None)


ANY = "any"

QUESTIONS: tuple[Question, ...] = (
    Question(
        id="level",
        prompt="What is your playing level?",
        default="intermediate",
        options=(
            Option("beginner", "Beginner", "Learning the basics, playing for less than a year"),
            Option("intermediate", "Intermediate", "Consistent rallies, starting to use the walls"),
            Option("advanced", "Advanced", "Solid technique, playing league or tournaments"),
            Option("pro", "Competition", "High-level competition player"),
        ),
    ),
    Question(
        id="play_style",
        prompt="How do you like to play?",
        default="all-round",
        options=(
            Option("control", "Defensive", "Patience, lobs, placement and long rallies"),
            Option("all-round", "All-round", "A bit of everything, adapting to each point"),
            Option("power", "Attacking", "Volleys, smashes and finishing points at the net"),
        ),
    ),
    Question(
        id="sweet_spot",
        prompt="What kind of sweet spot do you prefer?",
        default=ANY,
        help="The sweet spot is the area of the face where the ball comes out best.",
        options=(
            Option("large", "Large", "Forgiving on off-centre hits (round rackets)"),
            Option("medium", "Medium", "Balance between forgiveness and power (teardrop)"),
            Option("small", "Small", "Maximum power when you hit it right (diamond)"),
            Option(ANY, "No preference", "Let the recommender decide"),
        ),
    ),
    Question(
        id="hardness",
        prompt="How hard do you like the racket to feel?",
        default=ANY,
        options=(
            Option("soft", "Soft", "More ball exit with little effort, kinder to the arm"),
            Option("medium", "Medium", "Mix of touch and control"),
            Option("hard", "Hard", "Precise, with maximum power on full swings"),
            Option(ANY, "No preference", "Let the recommender decide"),
        ),
    ),
    Question(
        id="balance",
        prompt="Where do you want the weight of the racket?",
        default=ANY,
        options=(
            Option("low", "Low (handle)", "Light and manoeuvrable, great for defending"),
            Option("medium", "Medium", "Stable and versatile"),
            Option("high", "High (head)", "Head-heavy for extra power on smashes"),
            Option(ANY, "No preference", "Use my play style to decide"),
        ),
    ),
    Question(
        id="arm_issues",
        prompt="Do you have, or want to prevent, elbow or shoulder pain?",
        default="no",
        options=(
            Option("yes", "Yes", "Prioritise comfort and low vibration"),
            Option("no", "No", "No special needs"),
        ),
    ),
    Question(
        id="women_models",
        prompt="Are you interested in women's models (usually lighter)?",
        default=ANY,
        options=(
            Option("yes", "Yes, prefer them", "Prefer women's versions when available"),
            Option("no", "No", "Only standard models"),
            Option(ANY, "Indifferent", "Show both"),
        ),
    ),
    Question(
        id="budget",
        prompt="What is your maximum budget?",
        default=ANY,
        options=(
            Option("80", "Up to 80 EUR"),
            Option("120", "Up to 120 EUR"),
            Option("160", "Up to 160 EUR"),
            Option("220", "Up to 220 EUR"),
            Option("300", "Up to 300 EUR"),
            Option(ANY, "No limit"),
        ),
    ),
    Question(
        id="brands",
        prompt="Any favourite brands? (comma separated, empty for any)",
        default="",
        free_text=True,
    ),
)

QUESTIONS_BY_ID = {q.id: q for q in QUESTIONS}


def _none_if_any(value: str | None) -> str | None:
    return None if value in (None, "", ANY) else value


def build_profile(answers: dict[str, str]) -> UserProfile:
    """Turn ``{question_id: option_key}`` answers into a :class:`UserProfile`.

    Missing answers fall back to each question's default. Invalid values raise
    ``ValueError`` with a readable message.
    """
    unknown = sorted(set(answers) - set(QUESTIONS_BY_ID))
    if unknown:
        raise ValueError(
            f"Unknown question(s): {', '.join(unknown)}. Valid: {', '.join(QUESTIONS_BY_ID)}"
        )
    resolved: dict[str, str] = {}
    for q in QUESTIONS:
        value = str(answers.get(q.id, q.default)).strip()
        if not q.free_text and q.option(value.lower()) is None:
            valid = ", ".join(o.key for o in q.options)
            raise ValueError(f"Invalid answer {value!r} for {q.id!r}. Valid: {valid}")
        resolved[q.id] = value if q.free_text else value.lower()

    hardness = _none_if_any(resolved["hardness"])
    balance = _none_if_any(resolved["balance"])
    budget = _none_if_any(resolved["budget"])
    women = _none_if_any(resolved["women_models"])
    brands = tuple(b.strip().lower() for b in resolved["brands"].split(",") if b.strip())
    return UserProfile(
        level=Level(resolved["level"]),
        play_style=PlayStyle(resolved["play_style"]),
        hardness=Hardness(hardness) if hardness else None,
        sweet_spot=_none_if_any(resolved["sweet_spot"]),
        balance=Balance(balance) if balance else None,
        arm_issues=resolved["arm_issues"] == "yes",
        women_models=None if women is None else women == "yes",
        budget=float(budget) if budget else None,
        brands=brands,
    )

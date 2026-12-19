"""The questions asked to the player, as plain data.

Any front-end (the terminal UI today, a GUI later) can render ``QUESTIONS`` and
turn the answers into a :class:`UserProfile` with :func:`build_profile`.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from padel_recommender.models import Balance, Hardness, Level, PlayStyle, UserProfile


@dataclass(frozen=True)
class Option:
    key: str
    label: str
    hint: str = ""
    aliases: tuple[str, ...] = ()  # other ways to say it, in English or Spanish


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
            Option(
                "beginner",
                "Beginner",
                "Learning the basics, playing for less than a year",
                ("novice", "principiante", "iniciacion", "novato", "basico"),
            ),
            Option(
                "intermediate",
                "Intermediate",
                "Consistent rallies, starting to use the walls",
                ("intermedio", "medio"),
            ),
            Option(
                "advanced",
                "Advanced",
                "Solid technique, playing league or tournaments",
                ("avanzado",),
            ),
            Option(
                "pro",
                "Competition",
                "High-level competition player",
                ("professional", "expert", "competicion", "profesional", "experto"),
            ),
        ),
    ),
    Question(
        id="play_style",
        prompt="How do you like to play?",
        default="all-round",
        options=(
            Option(
                "control",
                "Defensive",
                "Patience, lobs, placement and long rallies",
                ("defence", "defense", "defensivo", "defensa"),
            ),
            Option(
                "all-round",
                "All-round",
                "A bit of everything, adapting to each point",
                ("allround", "balanced", "versatile", "polivalente", "equilibrado", "mixto"),
            ),
            Option(
                "power",
                "Attacking",
                "Volleys, smashes and finishing points at the net",
                ("attack", "aggressive", "ofensivo", "ataque", "atacante", "potencia", "agresivo"),
            ),
        ),
    ),
    Question(
        id="sweet_spot",
        prompt="What kind of sweet spot do you prefer?",
        default=ANY,
        help="The sweet spot is the area of the face where the ball comes out best.",
        options=(
            Option(
                "large",
                "Large",
                "Forgiving on off-centre hits (round rackets)",
                ("big", "round", "grande", "amplio", "redonda"),
            ),
            Option(
                "medium",
                "Medium",
                "Balance between forgiveness and power (teardrop)",
                ("teardrop", "medio", "mediano", "lagrima"),
            ),
            Option(
                "small",
                "Small",
                "Maximum power when you hit it right (diamond)",
                ("diamond", "pequeno", "reducido", "diamante"),
            ),
            Option(ANY, "No preference", "Let the recommender decide"),
        ),
    ),
    Question(
        id="hardness",
        prompt="How hard do you like the racket to feel?",
        default=ANY,
        options=(
            Option(
                "soft",
                "Soft",
                "More ball exit with little effort, kinder to the arm",
                ("blando", "blanda", "suave"),
            ),
            Option("medium", "Medium", "Mix of touch and control", ("medio", "media")),
            Option(
                "hard",
                "Hard",
                "Precise, with maximum power on full swings",
                ("firm", "stiff", "duro", "dura", "rigido", "rigida"),
            ),
            Option(ANY, "No preference", "Let the recommender decide"),
        ),
    ),
    Question(
        id="balance",
        prompt="Where do you want the weight of the racket?",
        default=ANY,
        options=(
            Option(
                "low",
                "Low (handle)",
                "Light and manoeuvrable, great for defending",
                ("low", "handle", "bajo", "puno", "mango"),
            ),
            Option("medium", "Medium", "Stable and versatile", ("medio", "equilibrado")),
            Option(
                "high",
                "High (head)",
                "Head-heavy for extra power on smashes",
                ("high", "head", "alto", "cabeza"),
            ),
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
            Option(
                "yes",
                "Yes, prefer them",
                "Prefer women's versions when available",
                ("women", "womens", "female", "mujer", "femenino", "femeninos"),
            ),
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
            Option(ANY, "No limit", aliases=("unlimited", "sin limite", "ilimitado")),
        ),
        extra={"amount": True},  # any amount in euros is accepted too
    ),
    Question(
        id="brands",
        prompt="Any favourite brands? (comma separated, empty for any)",
        default="",
        free_text=True,
    ),
)

QUESTIONS_BY_ID = {q.id: q for q in QUESTIONS}


# --------------------------------------------------------------------------- #
# Reading typed answers                                                       #
# --------------------------------------------------------------------------- #
# Words that mean yes, no or "no preference" in any question that has those
# options, in English and Spanish (compared without accents or punctuation).
YES_WORDS = ("yes", "y", "yeah", "yep", "sure", "ok", "true", "si", "s", "claro", "vale")
NO_WORDS = ("no", "n", "nope", "nah", "false")
ANY_WORDS = (
    "any",
    "no preference",
    "none",
    "indifferent",
    "whatever",
    "either",
    "both",
    "dont know",
    "not sure",
    "sin preferencia",
    "indiferente",
    "igual",
    "da igual",
    "me da igual",
    "cualquiera",
    "ninguna",
    "ninguno",
    "nada",
    "ambos",
    "no se",
)
COMMON_WORDS = {"yes": YES_WORDS, "no": NO_WORDS, ANY: ANY_WORDS}


def normalize(text: str) -> str:
    """Lower case, without accents, punctuation or extra spaces: "¡Sí!" -> "si"."""
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def _words(option: Option) -> tuple[list[str], list[str], tuple[str, ...]]:
    """(key and label, its other names, generic yes/no/any words), normalized.

    Generic words only count when typed in full: "b" is "blando", not "both".
    """
    main = [normalize(option.key), normalize(option.label)]
    other = [normalize(a) for a in option.aliases]
    return main, other, COMMON_WORDS.get(option.key, ())


def _amount(text: str) -> float | None:
    match = re.fullmatch(r"[^\d-]*?(\d+(?:[.,]\d+)?)\s*(?:€|e|eur|euro|euros)?\.?\s*", text.strip())
    return float(match.group(1).replace(",", ".")) if match else None


def answer_hint(question: Question) -> str:
    """How the question can be answered, for prompts and error messages."""
    count = len(question.options)
    keys = {o.key for o in question.options}
    if {"yes", "no"} <= keys:
        return f"1-{count} or yes/no (sí/no)"
    if question.extra.get("amount"):
        return f"1-{count} or any amount in EUR"
    return f"1-{count} or the answer's name"


def resolve_answer(question: Question, text: str | None) -> str:
    """Turn what the player typed into the option key (or budget amount).

    Accepts the option's number, its key or label, other names in English or
    Spanish ("duro", "avanzado"), yes/no words ("s", "sí", "y", "nope"), the
    start of a name when only one option fits ("adv"), and for the budget any
    amount in euros ("150", "150€", "hasta 150 euros"). Empty means the default.
    Raises ``ValueError`` with a helpful message otherwise.
    """
    raw = "" if text is None else str(text).strip()
    typed = normalize(raw)
    if question.free_text:
        return "" if typed in ANY_WORDS or typed == "no" else raw
    if not typed:
        return question.default

    options = question.options
    if typed.isdigit() and 1 <= int(typed) <= len(options):
        return options[int(typed) - 1].key

    words = {o.key: _words(o) for o in options}
    for option in options:
        if any(typed in group for group in words[option.key]):
            return option.key

    if question.extra.get("amount"):
        amount = _amount(raw)
        if amount is not None and amount > 0:
            whole = round(amount)
            return next((o.key for o in options if o.key == str(whole)), str(whole))

    # The start of a name, when only one option fits: first the key and label
    # ("adv" -> advanced), then the other names ("dur" -> hard).
    for tier in (0, 1):
        fits = [o for o in options if any(w.startswith(typed) for w in words[o.key][tier])]
        if len(fits) == 1:
            return fits[0].key
        if len(fits) > 1:
            names = " or ".join(o.label for o in fits)
            raise ValueError(
                f"{raw!r} could be {names}: type a bit more, or the number "
                f"({answer_hint(question)})."
            )

    raise ValueError(
        f"Invalid answer {raw!r} for {question.id!r}. Type {answer_hint(question)}. "
        f"Valid: {', '.join(o.key for o in options)}"
    )


def answer_label(question: Question, value: str) -> str:
    """The option's label for an answer, e.g. "Up to 150 EUR" for a typed budget."""
    option = question.option(value)
    if option:
        return option.label
    if question.extra.get("amount") and value.isdigit():
        return f"Up to {value} EUR"
    return value


def _none_if_any(value: str | None) -> str | None:
    return None if value in (None, "", ANY) else value


def build_profile(answers: dict[str, str]) -> UserProfile:
    """Turn ``{question_id: option_key}`` answers into a :class:`UserProfile`.

    Missing answers fall back to each question's default. Answers may be typed
    in any way :func:`resolve_answer` understands. Invalid values raise
    ``ValueError`` with a readable message.
    """
    unknown = sorted(set(answers) - set(QUESTIONS_BY_ID))
    if unknown:
        raise ValueError(
            f"Unknown question(s): {', '.join(unknown)}. Valid: {', '.join(QUESTIONS_BY_ID)}"
        )
    resolved = {q.id: resolve_answer(q, answers.get(q.id, q.default)) for q in QUESTIONS}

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

import pytest

from padel_recommender.models import Balance, Hardness, Level, PlayStyle
from padel_recommender.questionnaire import QUESTIONS, build_profile


def test_defaults_build_a_valid_profile():
    profile = build_profile({})
    assert profile.level == Level.INTERMEDIATE
    assert profile.play_style == PlayStyle.ALL_ROUND
    assert profile.hardness is None and profile.balance is None
    assert profile.budget is None and profile.women_models is None
    assert profile.brands == ()


def test_full_answers():
    profile = build_profile(
        {
            "level": "advanced",
            "play_style": "power",
            "sweet_spot": "small",
            "hardness": "hard",
            "balance": "high",
            "arm_issues": "yes",
            "women_models": "no",
            "budget": "220",
            "brands": "Bullpadel, NOX ",
        }
    )
    assert profile.level == Level.ADVANCED
    assert profile.hardness == Hardness.HARD
    assert profile.balance == Balance.HIGH
    assert profile.sweet_spot == "small"
    assert profile.arm_issues is True
    assert profile.women_models is False
    assert profile.budget == 220.0
    assert profile.brands == ("bullpadel", "nox")


def test_invalid_answer_is_rejected():
    with pytest.raises(ValueError, match="level"):
        build_profile({"level": "galactic"})


def test_every_default_is_a_valid_option():
    for q in QUESTIONS:
        if not q.free_text:
            assert q.option(q.default) is not None, q.id


def test_unknown_question_is_rejected():
    with pytest.raises(ValueError, match="Unknown question"):
        build_profile({"colour": "red"})


# --------------------------------------------------------------------------- #
# Typed answers (issue #1: answer yes/no questions directly)                  #
# --------------------------------------------------------------------------- #
from padel_recommender.questionnaire import (  # noqa: E402
    QUESTIONS_BY_ID,
    answer_label,
    normalize,
    resolve_answer,
)


@pytest.mark.parametrize(
    ("question", "typed", "expected"),
    [
        # yes/no in English and Spanish, any case, with accents and punctuation
        ("arm_issues", "s", "yes"),
        ("arm_issues", "Sí", "yes"),
        ("arm_issues", "si", "yes"),
        ("arm_issues", "¡SÍ!", "yes"),
        ("arm_issues", "y", "yes"),
        ("arm_issues", "Yes", "yes"),
        ("arm_issues", "yeah", "yes"),
        ("arm_issues", "n", "no"),
        ("arm_issues", "NO", "no"),
        ("arm_issues", "nope", "no"),
        ("women_models", "sí", "yes"),
        ("women_models", "no", "no"),
        ("women_models", "me da igual", "any"),
        ("women_models", "indiferente", "any"),
        ("women_models", "i", "any"),
        # numbers still work
        ("arm_issues", "1", "yes"),
        ("arm_issues", "2", "no"),
        ("level", "3", "advanced"),
        ("budget", "3", "160"),
        # option keys and labels
        ("level", "advanced", "advanced"),
        ("level", "Competition", "pro"),
        ("play_style", "all-round", "all-round"),
        ("play_style", "All round", "all-round"),
        ("balance", "Low (handle)", "low"),
        ("sweet_spot", "no preference", "any"),
        # Spanish names
        ("level", "avanzado", "advanced"),
        ("level", "Competición", "pro"),
        ("level", "principiante", "beginner"),
        ("play_style", "ofensivo", "power"),
        ("play_style", "defensivo", "control"),
        ("play_style", "polivalente", "all-round"),
        ("sweet_spot", "grande", "large"),
        ("sweet_spot", "diamante", "small"),
        ("hardness", "duro", "hard"),
        ("hardness", "blanda", "soft"),
        ("balance", "cabeza", "high"),
        ("balance", "puño", "low"),
        ("budget", "sin límite", "any"),
        # the start of a name, when only one option fits
        ("level", "adv", "advanced"),
        ("level", "inter", "intermediate"),
        ("level", "ini", "beginner"),
        ("play_style", "att", "power"),
        ("hardness", "s", "soft"),
        ("hardness", "b", "soft"),
        ("hardness", "dur", "hard"),
        ("sweet_spot", "s", "small"),
        # any budget in euros
        ("budget", "150", "150"),
        ("budget", "150€", "150"),
        ("budget", "150 eur", "150"),
        ("budget", "hasta 150 euros", "150"),
        ("budget", "99,5", "100"),
        ("budget", "220", "220"),
        # empty means the default
        ("arm_issues", "", "no"),
        ("level", "  ", "intermediate"),
    ],
)
def test_typed_answers_are_understood(question, typed, expected):
    assert resolve_answer(QUESTIONS_BY_ID[question], typed) == expected


@pytest.mark.parametrize(
    ("question", "typed", "message"),
    [
        ("play_style", "a", "could be All-round or Attacking"),
        ("level", "wizard", "Invalid answer 'wizard' for 'level'"),
        ("arm_issues", "maybe", "yes/no"),
        ("arm_issues", "3", "Invalid answer"),
        ("budget", "0", "any amount in EUR"),
        ("budget", "-50", "Invalid answer"),
    ],
)
def test_unclear_answers_explain_what_to_type(question, typed, message):
    with pytest.raises(ValueError, match=message):
        resolve_answer(QUESTIONS_BY_ID[question], typed)


def test_every_option_can_be_typed_by_number_key_and_label():
    for q in QUESTIONS:
        for number, option in enumerate(q.options, start=1):
            for typed in (str(number), option.key, option.label, option.label.upper()):
                assert resolve_answer(q, typed) == option.key, (q.id, typed)
            for alias in option.aliases:
                assert resolve_answer(q, alias) == option.key, (q.id, alias)


def test_no_alias_points_to_two_options_of_the_same_question():
    for q in QUESTIONS:
        seen = {}
        for option in q.options:
            for word in (option.key, option.label, *option.aliases):
                key = normalize(word)
                assert seen.setdefault(key, option.key) == option.key, (q.id, word)


def test_brands_accept_none_words():
    brands = QUESTIONS_BY_ID["brands"]
    assert resolve_answer(brands, "ninguna") == ""
    assert resolve_answer(brands, "any") == ""
    assert resolve_answer(brands, "Nox, Bullpadel") == "Nox, Bullpadel"


def test_build_profile_understands_typed_answers():
    profile = build_profile(
        {"level": "avanzado", "arm_issues": "sí", "hardness": "duro", "budget": "150€"}
    )
    assert profile.level == Level.ADVANCED
    assert profile.arm_issues is True
    assert profile.hardness == Hardness.HARD
    assert profile.budget == 150.0


def test_answer_label_for_a_typed_budget():
    budget = QUESTIONS_BY_ID["budget"]
    assert answer_label(budget, "150") == "Up to 150 EUR"
    assert answer_label(budget, "220") == "Up to 220 EUR"
    assert answer_label(budget, "any") == "No limit"

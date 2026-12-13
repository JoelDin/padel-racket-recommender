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

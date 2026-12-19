import json

import pytest

from padel_recommender.catalog import load_catalog, save_catalog
from padel_recommender.cli import main, resolve_brands
from padel_recommender.http import FetchError
from padel_recommender.prices import live


class OfflineClient:
    def fetch(self, url, use_cache=True):
        raise FetchError("no connection")

    def cached(self, url):
        return None


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """CLI tests never contact the shops: every download fails as if offline."""
    monkeypatch.setattr(live, "default_client", lambda: OfflineClient())


@pytest.fixture
def catalog_file(tmp_path, catalog):
    path = tmp_path / "rackets.json"
    save_catalog(catalog, path, generated_at="2026-01-01")
    return path


def test_catalog_round_trip(catalog_file, catalog):
    loaded = load_catalog(catalog_file)
    assert [r.id for r in loaded] == [r.id for r in catalog]
    assert loaded[0].offers[0].price == min(o.price for o in catalog[0].offers)


def test_json_output(catalog_file, capsys):
    code = main(["--catalog", str(catalog_file), "--json",
                 "-a", "level=beginner", "-a", "play_style=control"])  # fmt: skip
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    recs = payload["recommendations"]
    assert [r["rank"] for r in recs] == [1, 2, 3]
    assert recs[0]["racket"]["id"] == "soft-round"
    prices = [o["price"] for o in recs[0]["racket"]["offers"]]
    assert prices == sorted(prices)


def test_text_output_without_images(catalog_file, capsys):
    code = main(["--catalog", str(catalog_file), "--no-images",
                 "-a", "level=advanced", "-a", "play_style=power"])  # fmt: skip
    out = capsys.readouterr().out
    assert code == 0
    assert "Power Hard" in out
    assert "Where to buy it" in out
    assert "Decathlon" in out


def test_invalid_answer_returns_error(catalog_file, capsys):
    assert main(["--catalog", str(catalog_file), "-a", "level=wizard"]) == 2


def test_list_questions(capsys):
    assert main(["--list-questions"]) == 0
    assert "play_style" in capsys.readouterr().out


def test_resolve_brands_tolerates_typos():
    known, unknown = resolve_brands(("bulpadel", "NOX", "acme"), ["Bullpadel", "Nox", "Head"])
    assert known == ("bullpadel", "nox")
    assert unknown == ["acme"]


def test_offline_fallback_and_offline_flag_notes(catalog_file, capsys):
    main(["--catalog", str(catalog_file), "--no-images", "-a", "level=beginner"])
    out = " ".join(capsys.readouterr().out.split())
    assert "Could not reach the shops" in out and "2026-01-01" in out

    main(["--catalog", str(catalog_file), "--no-images", "--offline", "-a", "level=beginner"])
    out = " ".join(capsys.readouterr().out.split())
    assert "Offline mode" in out


def test_json_reports_price_source(catalog_file, capsys):
    main(["--catalog", str(catalog_file), "--json", "--offline"])
    assert json.loads(capsys.readouterr().out)["prices"].startswith("Offline mode")


def test_why_explains_a_racket(catalog_file, capsys):
    args = ["--catalog", str(catalog_file), "--no-images", "--offline", "-a", "level=beginner"]
    main([*args, "--why", "power hard"])
    out = " ".join(capsys.readouterr().out.split())
    assert "Why not?" in out and "Where it loses points" in out and "-a play_style=power" in out

    main([*args, "--why", "nothing like this"])
    assert "No racket called" in capsys.readouterr().out

    main(["--catalog", str(catalog_file), "--json", "--offline", "--why", "power hard"])
    why = json.loads(capsys.readouterr().out)["why"]
    assert why["racket"] and why["change_answers"]["play_style"] == "power"


def test_interactive_question_accepts_words_and_asks_again(monkeypatch):
    """Issue #1: yes/no questions can be answered with "s", "sí", "n"..."""
    from rich.console import Console

    from padel_recommender import cli
    from padel_recommender.questionnaire import QUESTIONS_BY_ID

    typed = iter(["quizás", "sí"])
    monkeypatch.setattr(cli.Prompt, "ask", lambda *args, **kwargs: next(typed))
    console = Console(record=True, width=100)
    answer = cli.ask_question(console, QUESTIONS_BY_ID["arm_issues"], 6, 9)
    assert answer == "yes"
    output = console.export_text()
    assert "yes/no (sí/no)" in output
    assert "Invalid answer 'quizás'" in output


def test_answers_flag_understands_spanish(catalog_file, capsys):
    args = ["--catalog", str(catalog_file), "--offline", "--json"]
    args += ["-a", "level=avanzado", "-a", "arm_issues=sí", "-a", "budget=150€"]
    assert main(args) == 0
    profile = json.loads(capsys.readouterr().out)["profile"]
    assert profile["level"] == "advanced"
    assert profile["arm_issues"] is True
    assert profile["budget"] == 150.0

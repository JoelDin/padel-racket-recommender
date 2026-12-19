"""Interactive terminal front-end."""

from __future__ import annotations

import argparse
import difflib
import json
import sys
from collections.abc import Sequence

from rich import box
from rich.columns import Columns
from rich.console import Console, Group
from rich.padding import Padding
from rich.panel import Panel
from rich.prompt import Prompt
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from padel_recommender import __version__
from padel_recommender.catalog import catalog_metadata, load_catalog, racket_to_dict
from padel_recommender.explain import Explanation, explain, find_rackets
from padel_recommender.models import Racket, Recommendation, UserProfile
from padel_recommender.prices.live import (
    RefreshReport,
    recommend_with_live_prices,
    refresh_rackets,
)
from padel_recommender.questionnaire import (
    ANY,
    QUESTIONS,
    QUESTIONS_BY_ID,
    Question,
    answer_hint,
    answer_label,
    build_profile,
    resolve_answer,
)
from padel_recommender.recommender import describe, recommend
from padel_recommender.stores import LINK_ONLY_STORES, STORES, get_store

ACCENT = "bright_green"
BADGE = "bold #0b1f0b on #4ade80"
MEDALS = ("1st", "2nd", "3rd")


# --------------------------------------------------------------------------- #
# Questionnaire                                                               #
# --------------------------------------------------------------------------- #
def ask_question(console: Console, question: Question, index: int, total: int) -> str:
    console.print()
    console.print(Text(f"[{index}/{total}] ", style="dim") + Text(question.prompt, style="bold"))
    if question.help:
        console.print(Text(question.help, style="dim italic"))

    if question.free_text:
        return Prompt.ask(
            Text("  Your answer ", style=ACCENT) + Text("(Enter = skip)", style="dim"),
            default=question.default,
            show_default=False,
            console=console,
        )

    table = Table.grid(padding=(0, 2))
    table.add_column(justify="right", style=ACCENT)
    table.add_column(style="bold")
    table.add_column(style="dim")
    table.add_column(style="dim italic")
    for number, option in enumerate(question.options, start=1):
        is_default = option.key == question.default
        table.add_row(f"{number})", option.label, option.hint, "← default" if is_default else "")
    console.print(Padding(table, (0, 0, 0, 2)))
    default_label = answer_label(question, question.default)
    prompt = Text("  Choose ", style=ACCENT) + Text(
        f"{answer_hint(question)}, Enter = {default_label}", style="dim"
    )
    while True:
        typed = Prompt.ask(prompt, default="", show_default=False, console=console)
        try:
            return resolve_answer(question, typed)
        except ValueError as exc:
            console.print(Text(f"  {exc}", style="red"))


def run_questionnaire(console: Console, brands: Sequence[str]) -> dict[str, str]:
    answers: dict[str, str] = {}
    for i, question in enumerate(QUESTIONS, start=1):
        if question.id == "brands" and brands:
            console.print()
            console.print(
                Text("  Brands in the catalog: ", style="dim")
                + Text(", ".join(brands), style="dim italic")
            )
        answers[question.id] = ask_question(console, question, i, len(QUESTIONS))
    return answers


def resolve_brands(wanted: Sequence[str], catalog_brands: Sequence[str]) -> tuple[tuple, list]:
    """Map typed brand names to catalog brands, tolerating typos ("bulpadel")."""
    by_key = {b.lower(): b.lower() for b in catalog_brands}
    known: list[str] = []
    unknown: list[str] = []
    for brand in wanted:
        match = difflib.get_close_matches(brand.lower(), list(by_key), n=1, cutoff=0.75)
        if match:
            known.append(by_key[match[0]])
        else:
            unknown.append(brand)
    return tuple(dict.fromkeys(known)), unknown


def profile_summary(answers: dict[str, str]) -> Text:
    parts = []
    for q in QUESTIONS:
        try:
            value = resolve_answer(q, answers.get(q.id, q.default))
        except ValueError:
            continue
        if q.free_text:
            if value.strip():
                parts.append(f"brands: {value.strip()}")
            continue
        if value == ANY:
            continue
        parts.append(f"{q.id.replace('_', ' ')}: {answer_label(q, value).lower()}")
    return Text(" · ".join(parts), style="dim")


# --------------------------------------------------------------------------- #
# Results                                                                      #
# --------------------------------------------------------------------------- #
def price_table(racket: Racket) -> Group:
    """Price ranking (cheapest first), product links, and link-only shops."""
    table = Table(box=box.SIMPLE_HEAD, show_edge=False, pad_edge=False, expand=False)
    table.add_column("#", justify="right", style="dim")
    table.add_column("Shop", style="bold")
    table.add_column("Price", justify="right")
    table.add_column("vs. cheapest", justify="right", style="dim")
    table.add_column("Stock")
    table.add_column("Checked", style="dim")

    offers = racket.sorted_offers()
    cheapest = racket.best_price
    links = Table.grid(padding=(0, 1))
    links.add_column(justify="right", style="dim", width=4)
    links.add_column(style="dim", overflow="fold")
    for rank, offer in enumerate(offers, start=1):
        store = get_store(offer.store)
        name = Text(store.name, style=f"link {offer.url}")
        price_style = f"bold {ACCENT}" if rank == 1 and offer.in_stock else ""
        diff = ""
        if offer.in_stock and cheapest is not None and offer.price > cheapest:
            diff = f"+{offer.price - cheapest:.2f}"
        stock = Text("in stock", style="green") if offer.in_stock else Text("sold out", style="red")
        checked = "live" if offer.live else offer.checked_at
        table.add_row(
            str(rank), name, Text(f"{offer.price:.2f} EUR", style=price_style), diff, stock, checked
        )
        links.add_row(f"{rank}.", Text(offer.url, style=f"link {offer.url}"))

    sold_here = {o.store for o in offers}
    extra = [STORES[s] for s in LINK_ONLY_STORES if s not in sold_here]
    parts: list = [table, links]
    if extra:
        names = [
            Text(store.name, style=f"underline link {store.search_link(racket.name)}")
            for store in extra
        ]
        others = Table.grid(padding=(0, 1))
        others.add_column(style="dim", no_wrap=True)
        others.add_column()
        others.add_row("  Also check:", Columns(names, padding=(0, 2)))
        parts.append(others)
    return Group(*parts)


def bullets(items: Sequence[str], marker: str, marker_style: str, text_style: str) -> Table:
    """Bulleted list with a hanging indent, so wrapped lines stay aligned."""
    grid = Table.grid(padding=(0, 1))
    grid.add_column(width=3, justify="right", style=marker_style)
    grid.add_column(ratio=1, style=text_style)
    for item in items:
        grid.add_row(marker, item)
    return grid


def specs_table(racket: Racket, per_row: int = 6) -> Table:
    """Key specs as a compact table: labels above values, ``per_row`` specs per line."""
    pairs = [
        ("Shape", racket.shape.value),
        ("Sweet spot", racket.sweet_spot),
        ("Balance", racket.balance.value),
        ("Feel", racket.hardness.value),
        ("Style", racket.play_style.value),
        ("Level", " / ".join(lv.value for lv in racket.levels)),
    ]
    table = Table.grid(padding=(0, 3))
    for _ in range(per_row):
        table.add_column(no_wrap=True)
    for start in range(0, len(pairs), per_row):
        chunk = pairs[start : start + per_row]
        if start:
            table.add_row()
        table.add_row(*(Text(label, style="dim") for label, _ in chunk))
        table.add_row(*(Text(value, style="bold") for _, value in chunk))
    return table


def recommendation_panel(
    rec: Recommendation, position: int, show_images: bool, width: int
) -> Panel:
    racket = rec.racket
    per_row = 6 if width >= 115 else 3
    body: list = [specs_table(racket, per_row), Text(""), Text(describe(racket))]

    if rec.reasons:
        body += [Text(""), Text("Why it suits you", style=f"bold {ACCENT}")]
        body.append(bullets(rec.reasons, "•", ACCENT, ""))
    if rec.warnings:
        body += [Text(""), bullets(rec.warnings, "!", "bold yellow", "yellow")]
    body += [
        Text(""),
        Text("Where to buy it (cheapest first)", style=f"bold {ACCENT}"),
        price_table(racket),
    ]
    info = Group(*body)

    content = info
    if show_images:
        from padel_recommender.images import racket_picture

        picture = racket_picture(racket.image_url) if racket.image_url else None
        if picture is not None:
            if width >= 100:
                grid = Table.grid(padding=(0, 3))
                grid.add_column(width=30, vertical="middle")
                grid.add_column(ratio=1)
                grid.add_row(picture, info)
                content = grid
            else:
                content = Group(picture, Text(""), info)

    best = racket.best_price
    price = f"  ·  from {best:.2f} EUR" if best is not None else ""
    title = Text.assemble(
        (
            f" {MEDALS[position] if position < 3 else f'#{position + 1}'} ",
            BADGE,
        ),
        (f"  {racket.name}  ", "bold"),
    )
    subtitle = Text(f"match {rec.score:.0f}%{price}", style="bold")
    return Panel(
        content,
        title=title,
        title_align="left",
        subtitle=subtitle,
        subtitle_align="right",
        border_style=ACCENT,
        padding=(1, 2),
    )


def show_results(
    console: Console,
    recs: list[Recommendation],
    notes: list[str],
    show_images: bool,
    source_note: str,
) -> None:
    console.print()
    console.print(Rule(Text("Your top rackets", style=f"bold {ACCENT}")))
    for note in notes:
        console.print(Text(f"  ! {note}", style="yellow"))
    if not recs:
        console.print(Text("No racket in the catalog matches those answers.", style="red"))
        return
    for i, rec in enumerate(recs):
        console.print()
        console.print(recommendation_panel(rec, i, show_images, console.width))
    console.print()
    console.print(
        Text(source_note + " Shop names are clickable links in most terminals.", style="dim")
    )


def _answer_label(question_id: str, value: str) -> str:
    return answer_label(QUESTIONS_BY_ID[question_id], value)


def why_panel(exp: Explanation | None, query: str, catalog_size: int) -> Panel:
    """How a racket the player asked about fits their answers."""
    if exp is None:
        body = Text.assemble(
            (f"No racket called “{query}” in the catalog ({catalog_size} rackets).\n", "bold"),
            "It may be sold out in every shop we check, or not sold by them. "
            "Try fewer words, e.g. just the model name.",
        )
        return Panel(body, title="Why not?", title_align="left", border_style="yellow")

    racket = exp.racket
    rows: list = [Text(exp.verdict, style="bold green" if exp.in_top else "bold")]
    if exp.gaps:
        rows.append(Text("\nWhere it loses points for your answers", style=f"bold {ACCENT}"))
        gaps = Table.grid(padding=(0, 2))
        for label, detail, points in exp.gaps:
            gaps.add_row(Text(f"-{points:.0f}", style="red"), Text(label, style="bold"), detail)
        rows.append(Padding(gaps, (0, 0, 0, 2)))
    if exp.changes:
        where = f"#{exp.ideal_rank}" if exp.ideal_rank else "?"
        rows.append(
            Text(
                f"\nAnswers that make it a perfect match (it would be {where})",
                style=f"bold {ACCENT}",
            )
        )
        changes = Table.grid(padding=(0, 2))
        for key, value in exp.changes.items():
            shown = value if key == "brands" else _answer_label(key, value)
            changes.add_row(Text(key.replace("_", " "), style="dim"), shown)
        rows.append(Padding(changes, (0, 0, 0, 2)))
        command = " ".join(
            f"-a {k}={v}" for k, v in exp.ideal_answers.items() if v not in ("any", "", "no")
        )
        rows.append(Text(f"\npadel-recommender {command}", style="dim"))
    if exp.others:
        names = ", ".join(r.name for r in exp.others)
        rows.append(Text(f"\nAlso matching “{query}”: {names}", style="dim"))
    return Panel(
        Group(*rows),
        title=Text.assemble(
            ("" if exp.in_top else "Why not? ", "bold"), (racket.name, f"bold {ACCENT}")
        ),
        subtitle=f"match {exp.score:.0f}%",
        subtitle_align="right",
        title_align="left",
        border_style=ACCENT if exp.in_top else "yellow",
        padding=(1, 2),
    )


def price_source_note(report: RefreshReport | None, meta: dict) -> str:
    """One line telling where the prices on screen come from."""
    snapshot = f"the catalog snapshot from {meta.get('generated_at', 'its last build')}"
    if report is None:
        return f"Offline mode: prices from {snapshot}."
    if report.total == 0 or report.live == report.total:
        return "Prices checked live in each shop just now."
    if report.live:
        return (
            "Some shops could not be reached: for them the last downloaded price is shown "
            "(see the Checked column)."
        )
    if report.cached:
        return (
            "Could not reach the shops (no connection?): showing the last downloaded prices "
            "(see the Checked column)."
        )
    return f"Could not reach the shops (no connection?): showing prices from {snapshot}."


# --------------------------------------------------------------------------- #
# Entry point                                                                  #
# --------------------------------------------------------------------------- #
def parse_answers(pairs: Sequence[str]) -> dict[str, str]:
    answers: dict[str, str] = {}
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(f"--answer expects key=value, got {pair!r}")
        key, value = pair.split("=", 1)
        answers[key.strip()] = value.strip()
    return answers


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="padel-recommender",
        description="Answer a few questions and get the 3 padel rackets that suit you best, "
        "with prices compared across Spanish shops.",
    )
    parser.add_argument(
        "-a",
        "--answer",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="answer a question non-interactively, e.g. -a level=advanced or -a arm_issues=sí "
        "(see --list-questions); unanswered questions use their default",
    )
    parser.add_argument(
        "--list-questions",
        action="store_true",
        help="print every question id and its valid values, then exit",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="don't contact the shops: use the prices stored in the catalog",
    )
    # Prices are live by default now; kept so old commands keep working.
    parser.add_argument("--live-prices", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--why",
        metavar="NAME",
        help='explain how a racket fits your answers, e.g. --why "nox ml10 pro cup"',
    )
    parser.add_argument("--no-images", action="store_true", help="do not draw racket photos")
    parser.add_argument("-n", "--top", type=int, default=3, help="number of rackets (default 3)")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--catalog", help="path to an alternative rackets.json")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def list_questions(console: Console) -> None:
    table = Table(box=box.SIMPLE_HEAD)
    table.add_column("key", style=ACCENT)
    table.add_column("question")
    table.add_column("values")
    table.add_column("default", style="dim")
    for q in QUESTIONS:
        values = (
            "free text, comma separated" if q.free_text else ", ".join(o.key for o in q.options)
        )
        table.add_row(q.id, q.prompt, values, q.default or "-")
    console.print(table)
    console.print(
        Text(
            "Answers can also be typed as the option's number, its name in English or Spanish "
            '("hard", "duro"), yes/no words ("y", "sí", "n"), the start of a name ("adv") '
            "or, for the budget, any amount in euros (-a budget=150).",
            style="dim",
        )
    )


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    console = Console(highlight=False)
    if args.list_questions:
        list_questions(console)
        return 0
    if args.top < 1:
        console.print("[red]--top must be at least 1[/red]")
        return 2

    rackets = load_catalog(args.catalog)
    meta = catalog_metadata(args.catalog)
    interactive = not args.answer and not args.json and sys.stdin.isatty()

    try:
        if interactive:
            console.print(
                Panel(
                    Text.assemble(
                        ("Padel Racket Recommender\n", f"bold {ACCENT}"),
                        ("Answer a few questions and get the rackets that suit your game, ", ""),
                        ("with prices from Spanish shops.\n", ""),
                        (
                            f"{len(rackets)} rackets in the catalog · prices from "
                            f"{meta.get('generated_at', '?')} · Ctrl+C to quit",
                            "dim",
                        ),
                    ),
                    border_style=ACCENT,
                    padding=(1, 2),
                )
            )
            brands = sorted({r.brand for r in rackets})
            answers = run_questionnaire(console, brands)
        else:
            answers = parse_answers(args.answer)
        profile: UserProfile = build_profile(answers)
    except ValueError as exc:
        console.print(f"[red]{exc}[/red]")
        return 2
    except (KeyboardInterrupt, EOFError):
        console.print("\n[dim]Bye![/dim]")
        return 130

    known, unknown = resolve_brands(profile.brands, [r.brand for r in rackets])
    profile.brands = known
    report: RefreshReport | None = None
    if args.offline:
        recs, notes = recommend(rackets, profile, top_n=args.top)
    else:
        with console.status("Checking today's prices in the shops...", spinner="dots"):
            if args.why:  # the racket asked about gets today's price and stock too
                refresh_rackets(find_rackets(rackets, args.why)[:1])
            recs, notes, report = recommend_with_live_prices(rackets, profile, top_n=args.top)
    if unknown:
        notes.insert(0, f"Unknown brand(s) ignored: {', '.join(unknown)}.")
    why = explain(rackets, profile, args.why, top_n=args.top) if args.why else None

    if args.json:
        payload = {
            "profile": {
                k: (v.value if hasattr(v, "value") else v) for k, v in profile.__dict__.items()
            },
            "notes": notes,
            "prices": price_source_note(report, meta),
            "recommendations": [
                {
                    "rank": i + 1,
                    "score": rec.score,
                    "reasons": rec.reasons,
                    "warnings": rec.warnings,
                    "description": describe(rec.racket),
                    "racket": racket_to_dict(rec.racket),
                }
                for i, rec in enumerate(recs)
            ],
        }
        if args.why:
            payload["why"] = (
                None
                if why is None
                else {
                    "racket": why.racket.name,
                    "score": why.score,
                    "rank": why.rank,
                    "in_top": why.in_top,
                    "verdict": why.verdict,
                    "gaps": [
                        {"criterion": c, "detail": d, "points": round(p, 1)} for c, d, p in why.gaps
                    ],
                    "change_answers": why.changes,
                    "rank_with_changes": why.ideal_rank,
                }
            )
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    if interactive:
        console.print()
        console.print(profile_summary(answers))
    show_results(console, recs, notes, not args.no_images, price_source_note(report, meta))
    if args.why:
        console.print()
        console.print(why_panel(why, args.why, len(rackets)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Render a sample recommendation to ``docs/demo.svg`` for the README.

Usage::

    python scripts/make_screenshot.py -a level=advanced -a play_style=power
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rich.console import Console

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from padel_recommender import cli  # noqa: E402
from padel_recommender.catalog import catalog_metadata, load_catalog  # noqa: E402
from padel_recommender.questionnaire import build_profile  # noqa: E402
from padel_recommender.recommender import recommend  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-a", "--answer", action="append", default=[])
    parser.add_argument("-n", "--top", type=int, default=1)
    parser.add_argument("--width", type=int, default=118)
    parser.add_argument("--output", type=Path, default=ROOT / "docs" / "demo.svg")
    args = parser.parse_args()

    answers = cli.parse_answers(args.answer)
    console = Console(record=True, width=args.width, force_terminal=True, color_system="truecolor")
    recs, notes = recommend(load_catalog(), build_profile(answers), top_n=args.top)
    console.print(cli.profile_summary(answers))
    note = f"Prices from the catalog snapshot of {catalog_metadata().get('generated_at')}."
    cli.show_results(console, recs, notes, True, note)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    console.save_svg(str(args.output), title="padel-recommender")
    print(f"Saved {args.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

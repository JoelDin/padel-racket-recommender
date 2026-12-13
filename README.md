# 🎾 Padel Racket Recommender

[![CI](https://github.com/JoelDin/padel-racket-recommender/actions/workflows/ci.yml/badge.svg)](https://github.com/JoelDin/padel-racket-recommender/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

A terminal app that asks about your game (level, attacking or defensive style, sweet spot,
hardness, balance, arm comfort, budget...) and recommends **the 3 padel rackets that suit you
best**. For each racket you get:

- a **photo of the racket, drawn right in your terminal**,
- a short **description** and **why it suits you** (and any caveats),
- a **price ranking across Spanish shops**, from cheapest to most expensive, with links.

![Demo](docs/demo.svg)

---

## Contents

- [Features](#features)
- [Quick start](#quick-start)
- [Usage](#usage)
- [The questions](#the-questions)
- [How the recommendation works](#how-the-recommendation-works)
- [Where the data comes from](#where-the-data-comes-from)
- [Updating the catalog](#updating-the-catalog)
- [Project structure](#project-structure)
- [Development](#development)
- [Roadmap](#roadmap)
- [Disclaimer](#disclaimer)

## Features

- **Interactive questionnaire** with sensible defaults: press Enter to accept the default for
  any question.
- **Transparent scoring**: every recommendation comes with a match percentage, the reasons it
  fits you and warnings when something might not suit you (for example a hard racket if you
  have elbow pain).
- **Real catalog**: ~300 rackets from 25 brands currently on sale in Spain, with real specs
  (shape, balance, hardness, core, face, level, play type) taken from shop listings, and more than
  500 prices.
- **Price comparison** across Padel Nuestro, PadelPoint and Zona de Padel, sorted cheapest
  first, with stock status and a link to each product page. Shops that block automated price
  reading (Decathlon, Padel Market, Street Padel, Time2Padel and Padel Pro Shop) get a one-click
  search link for the racket instead.
- **Live prices** on demand (`--live-prices`): re-reads the price from each shop's product page
  before showing the results.
- **Racket photos in the terminal**, drawn with Unicode half blocks in true colour. Works in any
  modern terminal, with no extra tools.
- **Scriptable**: answer the questions with flags and get JSON output (`--json`), handy for
  other tools or a future GUI.
- **Polite scraping**: honest User-Agent, `robots.txt` respected, per-shop rate limits, no
  search endpoints.

## Quick start

Requires **Python 3.10+**.

```bash
git clone https://github.com/JoelDin/padel-racket-recommender.git
cd padel-racket-recommender

# Option A: with uv (recommended)
uv run padel-recommender

# Option B: with pip in a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e .
padel-recommender
```

You can also run it as a module: `python -m padel_recommender`.

> **Tip:** use a terminal with true-colour support (most modern terminals: GNOME Terminal,
> Konsole, iTerm2, Windows Terminal, kitty, WezTerm, Alacritty, VS Code...) for the best-looking
> photos. Shop names in the price table are clickable links in terminals that support them.

## Usage

Interactive mode (default):

```bash
padel-recommender
```

Non-interactive mode. Answer only what you care about; the rest uses the defaults:

```bash
padel-recommender -a level=advanced -a play_style=power -a hardness=hard -a budget=220
```

Useful options:

| Option | What it does |
| --- | --- |
| `-a KEY=VALUE`, `--answer` | Answer a question without being asked (repeatable). |
| `--list-questions` | Show every question key and its valid values. |
| `--live-prices` | Refresh the prices of the recommended rackets from each shop. |
| `-n N`, `--top N` | Number of rackets to recommend (default 3). |
| `--no-images` | Do not draw the racket photos. |
| `--json` | Print the result as JSON instead of the visual report. |
| `--catalog PATH` | Use an alternative catalog file. |
| `--version` | Show the version. |

Example JSON output (trimmed):

```bash
padel-recommender -a level=beginner -a play_style=control --json
```

```json
{
  "profile": { "level": "beginner", "play_style": "control", "budget": null, "...": "..." },
  "notes": [],
  "recommendations": [
    {
      "rank": 1,
      "score": 99.5,
      "reasons": [
        "Designed for beginners like you.",
        "Built for control: placement, lobs and a solid defensive game."
      ],
      "warnings": [],
      "description": "Control-oriented racket with a round shape and a large, forgiving sweet spot. ...",
      "racket": {
        "brand": "Bullpadel",
        "model": "Discover CTR 2025",
        "shape": "round",
        "offers": [{ "store": "padelnuestro", "price": 47.95, "in_stock": true, "url": "..." }]
      }
    }
  ]
}
```

## The questions

| Key | Question | Values (default in **bold**) |
| --- | --- | --- |
| `level` | What is your playing level? | `beginner`, **`intermediate`**, `advanced`, `pro` |
| `play_style` | How do you like to play? | `control` (defensive), **`all-round`**, `power` (attacking) |
| `sweet_spot` | What kind of sweet spot do you prefer? | `large`, `medium`, `small`, **`any`** |
| `hardness` | How hard do you like the racket to feel? | `soft`, `medium`, `hard`, **`any`** |
| `balance` | Where do you want the weight? | `low`, `medium`, `high`, **`any`** |
| `arm_issues` | Elbow or shoulder pain (or want to prevent it)? | `yes`, **`no`** |
| `women_models` | Interested in women's models (usually lighter)? | `yes`, `no`, **`any`** |
| `budget` | Maximum budget in EUR | `80`, `120`, `160`, `220`, `300`, **`any`** |
| `brands` | Favourite brands | free text, comma separated (empty = any) |

### A quick padel racket glossary

- **Shape**: *round* rackets have a large, forgiving sweet spot and favour control; *diamond*
  rackets move the sweet spot up for maximum power but are less forgiving; *teardrop* and
  *hybrid* shapes sit in between.
- **Balance**: a *low* balance (weight towards the handle) makes the racket quick and easy to
  handle; a *high* balance (weight towards the head) adds power to smashes but tires the arm more.
- **Hardness**: *soft* cores give ball exit with little effort and absorb vibrations; *hard*
  cores are more precise and powerful on full swings but need good technique and a strong arm.

## How the recommendation works

Every racket in the catalog gets a score from 0 to 100, a weighted average of independent
criteria. Each criterion scores 1 for a perfect fit, a partial score for a near miss (for
example *medium* when you asked for *hard*) and 0 for a clear mismatch.

| Criterion | Weight | Notes |
| --- | --- | --- |
| Level | 24 | Rackets for a higher level score lower (they are demanding), rackets for a lower level a bit higher (you would outgrow them). Advanced players get specialised rackets ahead of "every level" ones. |
| Play style | 24 | Defensive → control rackets, attacking → power rackets. |
| Sweet spot | 14 | Derived from the shape. If you have no preference, beginners get a large sweet spot. |
| Hardness | 14 | If you have no preference, beginners get softer rackets. |
| Balance | 10 | If you have no preference, it follows your play style. |
| Arm comfort | 12 | Only when you report arm issues: favours soft, low-balance rackets. |
| Women's models | 6 / 18 | Women's models go after unisex ones unless you prefer them (then they get a strong boost) or exclude them (then they are filtered out). |
| Favourite brands | 8 | Only when you name some. |
| Popularity | 4 | Small bonus for rackets the shop features near the top of its catalog. |

Criteria you have no preference on are either inferred from your other answers (with a lower
weight) or left out of the average. Then:

1. Rackets that are **out of stock everywhere** or **over your budget** are filtered out. If
   fewer than three rackets fit your budget, the budget is relaxed by 25% and you are told so.
2. Rackets are sorted by score. Ties go to unisex models (unless you asked for women's
   models), then to rackets sold in more shops, then to the cheaper one.
3. Only **one racket per model line** is kept (no three colours or seasons of the same racket)
   and **at most two per brand**, unless you named that brand as a favourite.

Descriptions and "why it suits you" texts are generated from the racket's specs and your
answers, so they are always consistent with the data.

## Where the data comes from

The catalog (`src/padel_recommender/data/rackets.json`) is built by
[`scripts/build_catalog.py`](scripts/build_catalog.py) from public pages of Spanish shops:

| Shop | What is used | How it is read |
| --- | --- | --- |
| [Padel Nuestro](https://www.padelnuestro.com) | Specs, photo, price | Racket category pages + product pages |
| [PadelPoint](https://www.tiendapadelpoint.com) | Price | Product sitemap + product pages |
| [Zona de Padel](https://www.zonadepadel.es) | Price | Racket category pages + product pages |
| [Decathlon](https://www.decathlon.es) | Search link | Blocks automated clients (HTTP 403) |
| [Padel Market](https://padelmarket.com/es-eu), [Street Padel](https://www.streetpadel.com), [Time2Padel](https://time2padel.com), [Padel Pro Shop](https://padelproshop.com) | Search link | Their platform rejects automated clients (HTTP 429) |

Shops that refuse automated clients are not worked around: the app links to the racket's
search results on their website so you can check the price there with one click.

How prices are matched between shops:

- Every shop names rackets differently ("BULLPADEL VERTEX 04 25", "Bullpadel Vertex 04 2025",
  `bullpadel-vertex-04-25-113772-p`...). Names are normalised and compared with rules that
  **reject other products**: packs, accessories, other seasons, other model numbers and
  variants such as *Light*, *Woman*, *Comfort*, *Hybrid* or *Tour Final*.
- A matched product must also have a **plausible price** (between 60% and 160% of the reference
  price). When several seasons of the same racket match, the one with the closest price wins.
- Prices come from each product page's standard [schema.org](https://schema.org/Product) data,
  including stock status.

Prices in the catalog are a **snapshot** (the date is shown under the results). Use
`--live-prices` to refresh the prices of your recommendations from each shop before they are
shown; if a shop can't be reached, the snapshot price is kept.

## Updating the catalog

```bash
pip install -e ".[dev]"
python scripts/build_catalog.py            # ~200 rackets, takes a while because it is polite
python scripts/build_catalog.py --help     # options: --limit, --stores, --max-pages, --output
```

The builder:

- identifies itself with an honest User-Agent that links to this repository,
- respects each shop's `robots.txt` (including crawl delays) and never uses search pages,
- waits between requests to the same shop and backs off on HTTP 429 / 5xx,
- caches the pages it downloads in `scripts/.raw/` (git-ignored), so re-runs are fast and don't
  hit the shops again.

To regenerate the README screenshot: `python scripts/make_screenshot.py -a level=advanced -a play_style=power`.

## Project structure

```
padel-racket-recommender/
├── src/padel_recommender/
│   ├── cli.py             # Terminal UI (Rich): questionnaire, results, price table
│   ├── questionnaire.py   # Questions as plain data + answers → UserProfile
│   ├── recommender.py     # Scoring engine, explanations and descriptions
│   ├── models.py          # Dataclasses and enums (Racket, Offer, UserProfile...)
│   ├── catalog.py         # Load/save rackets.json
│   ├── naming.py          # Name normalisation and cross-shop matching
│   ├── images.py          # Download + render photos with half-block characters
│   ├── stores.py          # Supported shops
│   ├── http.py            # Polite HTTP client (robots.txt, throttling, cache)
│   ├── prices/
│   │   ├── extract.py     # schema.org / Open Graph price extraction
│   │   └── live.py        # Live price refresh
│   └── data/rackets.json  # The catalog
├── scripts/
│   ├── build_catalog.py   # Builds the catalog from the shops
│   └── make_screenshot.py # Renders docs/demo.svg
├── tests/                 # pytest suite
└── .github/workflows/     # CI: lint + tests on Python 3.10-3.13
```

The core (`models`, `questionnaire`, `recommender`, `catalog`, `prices`) has no terminal
dependencies, so a graphical interface can reuse it directly.

## Development

```bash
uv venv && uv pip install -e ".[dev]"     # or: python -m venv .venv && pip install -e ".[dev]"
pytest                                     # run the tests
ruff check . && ruff format --check .      # lint
```

## Roadmap

- [ ] Graphical interface (desktop or web) on top of the same core.
- [ ] More shops and weight data.
- [ ] Price history and alerts when a recommended racket drops in price.
- [ ] Spanish translation of the interface.

## Disclaimer

This is an independent, non-commercial project. It is not affiliated with, endorsed by or
sponsored by any of the shops or brands mentioned. Product names, photos and trademarks belong
to their owners; photos are loaded from the shops' own servers when you run the app. Prices
and stock change constantly: always check the final price on the shop's website before buying.

## License

[MIT](LICENSE)

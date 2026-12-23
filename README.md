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

Prefer tapping to typing? The same recommender runs as a web app for phones, tablets and
computers: [padel-racket-recommender-gui](https://github.com/JoelDin/padel-racket-recommender-gui).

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
  any question. Answer with the option's number or just type it: `s`, `sí`, `y` or `n` for
  yes/no questions, option names in English or Spanish (`hard`, `duro`, `avanzado`), the start
  of a name (`adv`) or any budget in euros (`150€`).
- **Transparent scoring**: every recommendation comes with a match percentage, the reasons it
  fits you and warnings when something might not suit you (for example a hard racket if you
  have elbow pain).
- **Real catalog**: ~650 rackets from 28 brands currently on sale in Spain, with real specs
  (shape, balance, hardness, core, face, level, play type) taken from shop listings, and more than
  1,000 prices.
- **Price comparison** across Padel Nuestro, PadelPoint and Zona de Padel, sorted cheapest
  first, with stock status and a link to each product page. Shops that block automated price
  reading (Decathlon, Padel Market, Street Padel, Time2Padel and Padel Pro Shop) get a one-click
  search link for the racket instead.
- **"Why not this one?"**: ask about any racket with `--why "nox ml10 pro cup"` to see where it
  ranks for you, which of your answers cost it points, and what to answer to get it as a match.
- **Live prices**: every time you run it, the prices and stock of your recommendations are read
  again from each shop (it takes a few seconds). If a racket turns out to be sold out, the next
  best one takes its place.
- **Works offline**: without a connection it shows the last prices it downloaded, or the
  catalog prices if there are none, and tells you so.
- **Racket photos in the terminal**, drawn with Unicode half blocks in true colour. Works in any
  modern terminal, with no extra tools.
- **Scriptable**: answer the questions with flags and get JSON output (`--json`), handy for
  other tools or a future GUI.
- **Polite scraping**: honest User-Agent, `robots.txt` respected, per-shop rate limits, no
  search endpoints.

## Quick start

Requires **Python 3.10+**. With [pipx](https://pipx.pypa.io), the same two lines work on Windows, macOS and Linux:

```bash
pipx install https://github.com/JoelDin/padel-racket-recommender/archive/refs/heads/main.zip
padel-recommender
```

<details>
<summary><b>I don't have pipx yet</b></summary>

| System | Commands |
|---|---|
| Windows | Install [Python](https://www.python.org/downloads/), then `py -m pip install --user pipx` and `py -m pipx ensurepath`, and open a new terminal |
| macOS | `brew install pipx` and `pipx ensurepath`, and open a new terminal |
| Fedora | `sudo dnf install pipx` |
| Debian, Ubuntu | `sudo apt install pipx` and `pipx ensurepath`, and open a new terminal |

</details>

To update the app and its racket catalog, `pipx upgrade padel-recommender`. To remove it,
`pipx uninstall padel-recommender`.

Or run it from a clone, for example to change the code:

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

Each question accepts several kinds of answer:

| You type | Example | Means |
| --- | --- | --- |
| The option's number | `2` | The second option. |
| Yes / no, in English or Spanish | `s`, `sí`, `y`, `yes`, `n`, `no` | Yes or No. |
| The option's name, in English or Spanish | `hard`, `duro`, `avanzado`, `cabeza` | That option. |
| The start of a name | `adv`, `dur`, `att` | The only option that starts like that. |
| "No preference" | `any`, `me da igual`, `indiferente` | No preference. |
| A budget in euros | `150`, `150€`, `hasta 150 euros` | Up to 150 EUR (any amount, not only the listed ones). |
| Nothing (Enter) | | The default answer. |

If an answer is unclear (`a` could be *All-round* or *Attacking*) it tells you and asks again.

Non-interactive mode. Answer only what you care about; the rest uses the defaults. Values
can be typed the same ways:

```bash
padel-recommender -a level=advanced -a play_style=power -a hardness=hard -a budget=220
padel-recommender -a level=avanzado -a arm_issues=sí -a budget=150
```

Useful options:

| Option | What it does |
| --- | --- |
| `-a KEY=VALUE`, `--answer` | Answer a question without being asked (repeatable). |
| `--list-questions` | Show every question key and its valid values. |
| `--offline` | Don't contact the shops: use the prices stored in the catalog. |
| `--why NAME` | Explain how a specific racket fits your answers (see below). |
| `-n N`, `--top N` | Number of rackets to recommend (default 3). |
| `--no-images` | Do not draw the racket photos. |
| `--json` | Print the result as JSON instead of the visual report. |
| `--catalog PATH` | Use an alternative catalog file. |
| `--version` | Show the version. |

### Why isn't my racket recommended?

Expected a particular racket and didn't get it? Ask about it with `--why` (it works with the
questionnaire too):

```bash
padel-recommender -a level=advanced -a play_style=control --why "vertex 05"
```

```
╭─ Why not? Bullpadel Vertex 05 ─────────────────────────────────────────────────╮
│  It ranks #174 for your answers: it scores 48% and your top 3 starts at 97%.   │
│                                                                                │
│  Where it loses points for your answers                                        │
│    -41  Play style  power racket; you play control                             │
│    -10  Balance     high balance; control players suit low                     │
│                                                                                │
│  Answers that make it a perfect match (it would be #1)                         │
│    play style  Attacking                                                       │
│    sweet spot  Small                                                           │
│    hardness    Hard                                                            │
│    balance     High (head)                                                     │
╰──────────────────────────────────────────────────────────────────── match 48% ─╯
```

It also tells you when a racket can't be recommended at all (sold out everywhere, over your
budget) or when another racket of the same line already takes its place.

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
| Popularity | 4 | Small bonus for rackets a shop features near the top of its racket catalog. |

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
| [Zona de Padel](https://www.zonadepadel.es) | Price; specs and photo of rackets Padel Nuestro doesn't sell | Racket category pages + product pages |
| [Decathlon](https://www.decathlon.es) | Search link | Blocks automated clients (HTTP 403) |
| [Padel Market](https://padelmarket.com/es-eu), [Street Padel](https://www.streetpadel.com), [Time2Padel](https://time2padel.com), [Padel Pro Shop](https://padelproshop.com) | Search link | Their platform rejects automated clients (HTTP 429) |

Padel Nuestro is the reference catalog: it has the most complete specs. Every one of its rackets
is read, including those it has sold out, which stay in the catalog only if another shop still
sells them. Rackets that only Zona de Padel sells are added from its product pages; that shop
doesn't publish the balance, so it is derived from the shape (diamond → high, teardrop →
medium, round → low for control rackets, medium otherwise), which matches Padel Nuestro's data
for most rackets both shops sell.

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

### How prices stay up to date

| Situation | Prices shown | "Checked" column |
| --- | --- | --- |
| Normal run (online) | Read from each shop right now | `live` |
| A shop can't be reached | The last price downloaded from that shop | date and time of that download |
| Never downloaded and offline | The price stored in the catalog | catalog date |
| `--offline` | The price stored in the catalog | catalog date |

A line under the results always says where the prices come from. Downloaded product pages are
kept in your user cache folder (`~/.cache/padel-recommender` on Linux,
`%LOCALAPPDATA%\padel-recommender` on Windows; override it with `PADEL_RECOMMENDER_CACHE`).

The catalog itself (which rackets exist, their specs and the shops that sell them) is rebuilt
with the script below.

## Updating the catalog

```bash
pip install -e ".[dev]"
python scripts/build_catalog.py            # ~650 rackets, takes a while because it is polite
python scripts/build_catalog.py --refresh  # download everything again, ignoring the cache
python scripts/build_catalog.py --help     # options: --limit, --stores, --max-pages, --output
```

The builder:

- identifies itself with an honest User-Agent that links to this repository,
- respects each shop's `robots.txt` (including crawl delays) and never uses search pages,
- waits between requests to the same shop and backs off on HTTP 429 / 5xx,
- asks for compressed pages, so each product page is ~8x smaller to download,
- caches the pages it downloads in `scripts/.raw/` (git-ignored) for **12 hours**: a re-run within
  that time resumes quickly, a later one downloads everything again (`--refresh` forces it). If a
  page can't be downloaded, the last cached copy is used and the builder says so.

To regenerate the README screenshot: `python scripts/make_screenshot.py -a level=advanced -a play_style=power`.

## Project structure

```
padel-racket-recommender/
├── src/padel_recommender/
│   ├── cli.py             # Terminal UI (Rich): questionnaire, results, price table
│   ├── questionnaire.py   # Questions as plain data + answers → UserProfile
│   ├── recommender.py     # Scoring engine, reasons and descriptions
│   ├── explain.py         # "Why not this racket?" explanations (--why)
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

The core (`models`, `questionnaire`, `recommender`, `explain`, `catalog`, `prices`) has no terminal
dependencies, so a graphical interface can reuse it directly.

## Development

```bash
uv venv && uv pip install -e ".[dev]"     # or: python -m venv .venv && pip install -e ".[dev]"
pytest                                     # run the tests
ruff check . && ruff format --check .      # lint
```

## Roadmap

- [x] Graphical interface: [padel-racket-recommender-gui](https://github.com/JoelDin/padel-racket-recommender-gui), a web app for phones, tablets and computers built on this package.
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

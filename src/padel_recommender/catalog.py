"""Load and save the racket catalog (``data/rackets.json``)."""

from __future__ import annotations

import json
from dataclasses import asdict
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

from padel_recommender.models import (
    Audience,
    Balance,
    Hardness,
    Level,
    Offer,
    PlayStyle,
    Racket,
    Shape,
)

CATALOG_FILE = "rackets.json"


def racket_from_dict(data: dict[str, Any]) -> Racket:
    return Racket(
        id=data["id"],
        brand=data["brand"],
        model=data["model"],
        shape=Shape(data["shape"]),
        balance=Balance(data["balance"]),
        hardness=Hardness(data["hardness"]),
        levels=tuple(Level(lv) for lv in data["levels"]),
        play_style=PlayStyle(data["play_style"]),
        audience=Audience(data.get("audience", "unisex")),
        core=data.get("core", ""),
        face=data.get("face", ""),
        finish=data.get("finish", ""),
        weight=data.get("weight", ""),
        image_url=data.get("image_url", ""),
        popularity=float(data.get("popularity", 0.0)),
        offers=[Offer(**offer) for offer in data.get("offers", [])],
    )


def racket_to_dict(racket: Racket) -> dict[str, Any]:
    data = asdict(racket)
    for key in ("shape", "balance", "hardness", "play_style", "audience"):
        data[key] = getattr(racket, key).value
    data["levels"] = [lv.value for lv in racket.levels]
    data["offers"] = [
        {k: v for k, v in asdict(o).items() if k != "live"} for o in racket.sorted_offers()
    ]
    return data


def _default_path() -> Path:
    return Path(str(resources.files("padel_recommender") / "data" / CATALOG_FILE))


@lru_cache(maxsize=4)
def _load_cached(path: str) -> tuple[dict[str, Any], tuple[Racket, ...]]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    rackets = tuple(racket_from_dict(item) for item in raw["rackets"])
    meta = {k: v for k, v in raw.items() if k != "rackets"}
    return meta, rackets


def load_catalog(path: Path | str | None = None) -> list[Racket]:
    """Return a fresh list of rackets (safe to mutate)."""
    import copy

    _, rackets = _load_cached(str(path or _default_path()))
    return [copy.deepcopy(r) for r in rackets]


def catalog_metadata(path: Path | str | None = None) -> dict[str, Any]:
    meta, _ = _load_cached(str(path or _default_path()))
    return dict(meta)


def save_catalog(rackets: list[Racket], path: Path | str, **metadata: Any) -> None:
    payload = {**metadata, "count": len(rackets), "rackets": [racket_to_dict(r) for r in rackets]}
    Path(path).write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )

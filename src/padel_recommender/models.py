"""Core data model shared by the catalog, the recommender and any user interface.

Everything here is plain dataclasses + enums so that a future GUI can reuse it as-is.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from padel_recommender.naming import family_key


class Shape(str, Enum):
    ROUND = "round"
    TEARDROP = "teardrop"
    DIAMOND = "diamond"
    HYBRID = "hybrid"


class Balance(str, Enum):
    LOW = "low"  # towards the handle: manoeuvrable, control
    MEDIUM = "medium"
    HIGH = "high"  # towards the head: power, harder to handle


class Hardness(str, Enum):
    SOFT = "soft"
    MEDIUM = "medium"
    HARD = "hard"


class Level(str, Enum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"
    PRO = "pro"

    @property
    def rank(self) -> int:
        return list(Level).index(self)


class PlayStyle(str, Enum):
    CONTROL = "control"
    ALL_ROUND = "all-round"
    POWER = "power"


class Audience(str, Enum):
    UNISEX = "unisex"
    WOMEN = "women"


# Ordinal helpers: each enum mapped to a 0..2 scale so distances can be computed.
SCALE: dict[Enum, int] = {
    Balance.LOW: 0,
    Balance.MEDIUM: 1,
    Balance.HIGH: 2,
    Hardness.SOFT: 0,
    Hardness.MEDIUM: 1,
    Hardness.HARD: 2,
    PlayStyle.CONTROL: 0,
    PlayStyle.ALL_ROUND: 1,
    PlayStyle.POWER: 2,
}


@dataclass(frozen=True)
class Offer:
    """A racket on sale in a given shop."""

    store: str  # store id, see padel_recommender.stores
    url: str
    price: float  # EUR, VAT included
    in_stock: bool = True
    checked_at: str = ""  # ISO date of the last time the price was read
    live: bool = False  # True when the price was refreshed during this run


@dataclass
class Racket:
    id: str
    brand: str
    model: str
    shape: Shape
    balance: Balance
    hardness: Hardness
    levels: tuple[Level, ...]
    play_style: PlayStyle
    audience: Audience = Audience.UNISEX
    core: str = ""
    face: str = ""
    finish: str = ""
    weight: str = ""  # e.g. "360-375 g" when the shop publishes it
    image_url: str = ""
    popularity: float = 0.0  # 0..1, from the reference shop's own ranking
    offers: list[Offer] = field(default_factory=list)

    @property
    def name(self) -> str:
        return f"{self.brand} {self.model}"

    @property
    def family(self) -> str:
        """Model family used to avoid recommending three variants of the same racket."""
        return family_key(self.brand, self.model)

    @property
    def sweet_spot(self) -> str:
        return {
            Shape.ROUND: "large",
            Shape.TEARDROP: "medium",
            Shape.HYBRID: "medium",
            Shape.DIAMOND: "small",
        }[self.shape]

    def sorted_offers(self) -> list[Offer]:
        """Offers ordered from cheapest to most expensive, in-stock first."""
        return sorted(self.offers, key=lambda o: (not o.in_stock, o.price))

    @property
    def best_price(self) -> float | None:
        in_stock = [o.price for o in self.offers if o.in_stock]
        prices = in_stock or [o.price for o in self.offers]
        return min(prices) if prices else None


@dataclass
class UserProfile:
    """Answers given by the player. ``None`` means "no preference"."""

    level: Level = Level.INTERMEDIATE
    play_style: PlayStyle = PlayStyle.ALL_ROUND
    hardness: Hardness | None = None
    sweet_spot: str | None = None  # "large" | "medium" | "small"
    balance: Balance | None = None
    arm_issues: bool = False
    women_models: bool | None = None  # True: prefer, False: exclude, None: indifferent
    budget: float | None = None  # max EUR
    brands: tuple[str, ...] = ()  # preferred brands, lowercase; empty = any


@dataclass
class Recommendation:
    racket: Racket
    score: float  # 0..100
    reasons: list[str]
    warnings: list[str] = field(default_factory=list)

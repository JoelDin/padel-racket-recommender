import pytest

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


def make_racket(
    rid: str,
    shape: Shape,
    balance: Balance,
    hardness: Hardness,
    levels: tuple[Level, ...],
    style: PlayStyle,
    price: float = 150.0,
    brand: str = "Brand",
    audience: Audience = Audience.UNISEX,
    in_stock: bool = True,
) -> Racket:
    return Racket(
        id=rid,
        brand=brand,
        model=rid.replace("-", " ").title(),
        shape=shape,
        balance=balance,
        hardness=hardness,
        levels=levels,
        play_style=style,
        audience=audience,
        offers=[
            Offer("padelnuestro", f"https://example.com/{rid}", price, in_stock),
            Offer("zonadepadel", f"https://example.org/{rid}", price + 10, in_stock),
        ],
    )


@pytest.fixture
def catalog() -> list[Racket]:
    B, M, A, P = Level.BEGINNER, Level.INTERMEDIATE, Level.ADVANCED, Level.PRO
    return [
        make_racket("soft-round", Shape.ROUND, Balance.LOW, Hardness.SOFT, (B, M),
                    PlayStyle.CONTROL, 70, brand="Alpha"),
        make_racket("soft-round-w", Shape.ROUND, Balance.LOW, Hardness.SOFT, (B, M),
                    PlayStyle.CONTROL, 65, brand="Alpha", audience=Audience.WOMEN),
        make_racket("control-pro", Shape.ROUND, Balance.LOW, Hardness.MEDIUM, (A, P),
                    PlayStyle.CONTROL, 220, brand="Beta"),
        make_racket("allround-mid", Shape.TEARDROP, Balance.MEDIUM, Hardness.MEDIUM, (M, A),
                    PlayStyle.ALL_ROUND, 140, brand="Gamma"),
        make_racket("hybrid-mid", Shape.HYBRID, Balance.MEDIUM, Hardness.MEDIUM, (M,),
                    PlayStyle.ALL_ROUND, 110, brand="Delta"),
        make_racket("power-hard", Shape.DIAMOND, Balance.HIGH, Hardness.HARD, (A, P),
                    PlayStyle.POWER, 280, brand="Beta"),
        make_racket("power-medium", Shape.DIAMOND, Balance.HIGH, Hardness.MEDIUM, (M, A),
                    PlayStyle.POWER, 180, brand="Gamma"),
        make_racket("power-soldout", Shape.DIAMOND, Balance.HIGH, Hardness.HARD, (A, P),
                    PlayStyle.POWER, 90, brand="Omega", in_stock=False),
    ]  # fmt: skip

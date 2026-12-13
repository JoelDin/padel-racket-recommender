"""Spanish online shops whose prices are compared."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote_plus


@dataclass(frozen=True)
class Store:
    id: str
    name: str
    homepage: str
    search_url: str  # format string with {query}
    # False for shops that block automated price reading: they are shown as a
    # "check price" search link instead of a price.
    priced: bool = True

    def search_link(self, query: str) -> str:
        return self.search_url.format(query=quote_plus(query))


STORES: dict[str, Store] = {
    s.id: s
    for s in (
        Store(
            "padelnuestro",
            "Padel Nuestro",
            "https://www.padelnuestro.com",
            "https://www.padelnuestro.com/catalogsearch/result/?q={query}",
        ),
        Store(
            "padelpoint",
            "PadelPoint",
            "https://www.tiendapadelpoint.com",
            "https://www.tiendapadelpoint.com/index.php?route=product/search&search={query}",
        ),
        Store(
            "zonadepadel",
            "Zona de Padel",
            "https://www.zonadepadel.es",
            "https://www.zonadepadel.es/busqueda?controller=search&s={query}",
        ),
        Store(
            "decathlon",
            "Decathlon",
            "https://www.decathlon.es",
            "https://www.decathlon.es/es/search?Ntt={query}",
            priced=False,
        ),
        Store(
            "padelmarket",
            "Padel Market",
            "https://padelmarket.com/es-eu",
            "https://padelmarket.com/es-eu/search?q={query}",
            priced=False,
        ),
        Store(
            "streetpadel",
            "Street Padel",
            "https://www.streetpadel.com",
            "https://www.streetpadel.com/search?q={query}",
            priced=False,
        ),
        Store(
            "time2padel",
            "Time2Padel",
            "https://time2padel.com",
            "https://time2padel.com/search?q={query}",
            priced=False,
        ),
        Store(
            "padelproshop",
            "Padel Pro Shop",
            "https://padelproshop.com",
            "https://padelproshop.com/search?q={query}",
            priced=False,
        ),
    )
}

LINK_ONLY_STORES: tuple[str, ...] = tuple(s.id for s in STORES.values() if not s.priced)


def get_store(store_id: str) -> Store:
    try:
        return STORES[store_id]
    except KeyError:
        return Store(store_id, store_id.title(), "", "")

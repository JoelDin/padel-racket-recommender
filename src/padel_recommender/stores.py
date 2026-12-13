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
            "streetpadel",
            "Street Padel",
            "https://www.streetpadel.com",
            "https://www.streetpadel.com/search?q={query}",
        ),
        Store(
            "padelproshop",
            "Padel Pro Shop",
            "https://padelproshop.com",
            "https://padelproshop.com/search?q={query}",
        ),
        Store(
            "decathlon",
            "Decathlon",
            "https://www.decathlon.es",
            "https://www.decathlon.es/es/search?Ntt={query}",
        ),
    )
}


def get_store(store_id: str) -> Store:
    try:
        return STORES[store_id]
    except KeyError:
        return Store(store_id, store_id.title(), "", "")

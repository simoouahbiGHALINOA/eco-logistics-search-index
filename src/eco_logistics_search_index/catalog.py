"""Shipment catalog and logistics-focused search API."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from pathlib import Path

from .search import SearchResult, SQLiteInvertedIndex

_WEIGHTS = {
    "shipment_id": 4.0,
    "origin": 2.5,
    "destination": 2.5,
    "route": 3.0,
    "status": 1.8,
    "carrier": 1.5,
    "mode": 1.2,
    "notes": 0.7,
}


@dataclass(frozen=True)
class Shipment:
    shipment_id: str
    origin: str
    destination: str
    status: str
    route: tuple[str, ...] = ()
    carrier: str = ""
    mode: str = ""
    notes: str = ""

    def __post_init__(self) -> None:
        for name in ("shipment_id", "origin", "destination", "status"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} must not be empty")
        object.__setattr__(self, "route", tuple(str(stop) for stop in self.route))


class LogisticsSearchIndex:
    """Index shipments and route stops for operational discovery."""

    def __init__(self, database: str | Path) -> None:
        self._index = SQLiteInvertedIndex(database, _WEIGHTS)

    def index_shipment(self, shipment: Shipment | Mapping[str, object]) -> None:
        record = shipment if isinstance(shipment, Shipment) else Shipment(**dict(shipment))
        self._index.index(record.shipment_id, asdict(record))

    def search(
        self,
        query: str,
        *,
        filters: Mapping[str, str] | None = None,
        limit: int = 10,
    ) -> list[SearchResult]:
        return self._index.search(query, filters=filters, limit=limit)

    def remove_shipment(self, shipment_id: str) -> bool:
        return self._index.remove(shipment_id)

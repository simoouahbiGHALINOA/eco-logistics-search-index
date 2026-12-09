# eco-logistics-search-index

A small, persistent Python search service for shipment discovery and route lookup. It indexes shipment identifiers, origin/destination, carrier, mode, status, notes, and every stop in a shipment's route.

## Install and run

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m eco_logistics_search_index
```

## Use the index

```python
from eco_logistics_search_index import LogisticsSearchIndex, Shipment

index = LogisticsSearchIndex("shipments.sqlite")
index.index_shipment(Shipment(
    shipment_id="SHP-1042",
    origin="Rotterdam",
    destination="Lyon",
    status="in transit",
    route=("Antwerp", "Brussels", "Paris"),
    carrier="Northstar Freight",
    mode="rail",
))
for hit in index.search("Antwerp Lyon", filters={"status": "in transit"}):
    print(hit.document["shipment_id"], hit.score)
```

`index_shipment` accepts a `Shipment` or a mapping with the same fields. Indexing the same shipment ID replaces its prior searchable record; `remove_shipment` deletes it. Search returns deterministic, scored results and the matched terms. Queries are case-insensitive; exact field filters are optional and case-insensitive.

## Ranking and storage

A local SQLite inverted index stores one posting per term, shipment, and field. BM25-style term frequency and inverse document frequency are combined with field boosts (route, endpoints, and shipment ID rank above notes); contiguous phrase and whole-field matches receive additional boosts. Ties are ordered by shipment ID. There are no external services or runtime dependencies.

The original `EcoLogisticsSearchIndexStore` append/verify event API remains available for compatibility. See [architecture](docs/architecture.md) for schema and boundaries.

## Tests

```powershell
python -m unittest discover -s tests -v
ruff check .
python -m compileall -q src tests
python -m pip wheel --no-deps --no-build-isolation . -w dist
```

## Scope

Designed for embedded/offline shipment catalogs. Multi-node coordination, geospatial distance calculations, carrier integrations, and authentication are out of scope.

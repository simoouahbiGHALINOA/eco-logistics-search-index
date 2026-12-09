# Architecture

## Domain model

`Shipment` is the searchable catalog record: shipment ID, origin, destination, status, ordered route stops, carrier, transport mode, and free-text notes. The domain API validates non-empty identifiers, endpoints, and status before indexing. An upsert replaces the prior document with the same ID.

## Index and ranking

`LogisticsSearchIndex` adapts shipment records to the reusable `SQLiteInvertedIndex`. SQLite stores canonical JSON documents, field-level token counts (postings), and field lengths. Postings are indexed by term and document. Search gathers candidate documents by query terms, applies optional exact field filters, and calculates a BM25-style score using inverse document frequency and length normalization. Field weights favor route stops, endpoints, and IDs over notes. Ordered phrase and whole-field matches boost scores. Results sort by descending score, then shipment ID for deterministic ties.

Search is local and synchronous; an empty/punctuation-only query returns no results. `remove_shipment` removes the record and its postings through SQLite foreign-key cascades. The existing digest-linked `EcoLogisticsSearchIndexStore` is retained as a compatibility API, separate from searchable shipment data.

## Boundaries

The database is an application-owned local SQLite file. The package does not provide synchronization across replicas, external carrier APIs, geospatial routing, access control, or deployment hosting. `docs/index.html` is a static project overview; the Pages workflow publishes `docs/` from `main`.

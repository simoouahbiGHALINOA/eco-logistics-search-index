"""SQLite-backed inverted index and deterministic BM25-style ranking."""

from __future__ import annotations

import json
import math
import re
import sqlite3
from collections import defaultdict
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

_TOKEN = re.compile(r"[\w]+", re.UNICODE)


def tokenize(value: str) -> list[str]:
    return _TOKEN.findall(value.casefold())


def _field_text(value: object) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, (list, tuple)):
        return " ".join(str(part) for part in value if part is not None)
    if isinstance(value, (int, float)):
        return str(value)
    return ""


@dataclass(frozen=True)
class SearchResult:
    document_id: str
    document: dict[str, object]
    score: float
    matched_terms: tuple[str, ...]


class SQLiteInvertedIndex:
    """Store documents and field-level term frequencies in a local SQLite DB."""

    def __init__(self, database: str | Path, field_weights: Mapping[str, float]) -> None:
        self.database = str(database)
        self.field_weights = dict(field_weights)
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS documents "
                "(doc_id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS postings "
                "(term TEXT NOT NULL, doc_id TEXT NOT NULL REFERENCES documents(doc_id) "
                "ON DELETE CASCADE, field TEXT NOT NULL, frequency INTEGER NOT NULL, "
                "PRIMARY KEY(term, doc_id, field))"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS postings_by_document ON postings(doc_id)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS field_lengths "
                "(doc_id TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE, "
                "field TEXT NOT NULL, length INTEGER NOT NULL, PRIMARY KEY(doc_id, field))"
            )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database)
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def index(self, document_id: str, document: Mapping[str, object]) -> None:
        if not document_id.strip():
            raise ValueError("document_id must not be empty")
        payload = json.dumps(dict(document), sort_keys=True, ensure_ascii=False)
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO documents(doc_id, payload) VALUES (?, ?) "
                "ON CONFLICT(doc_id) DO UPDATE SET payload=excluded.payload",
                (document_id, payload),
            )
            connection.execute("DELETE FROM postings WHERE doc_id = ?", (document_id,))
            connection.execute("DELETE FROM field_lengths WHERE doc_id = ?", (document_id,))
            postings: list[tuple[str, str, str, int]] = []
            lengths: list[tuple[str, str, int]] = []
            for field, value in document.items():
                terms = tokenize(_field_text(value))
                if not terms:
                    continue
                lengths.append((document_id, field, len(terms)))
                frequencies: dict[str, int] = defaultdict(int)
                for term in terms:
                    frequencies[term] += 1
                postings.extend(
                    (term, document_id, field, frequency)
                    for term, frequency in frequencies.items()
                )
            connection.executemany(
                "INSERT INTO postings(term, doc_id, field, frequency) VALUES (?, ?, ?, ?)",
                postings,
            )
            connection.executemany(
                "INSERT INTO field_lengths(doc_id, field, length) VALUES (?, ?, ?)", lengths
            )

    def remove(self, document_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM documents WHERE doc_id = ?", (document_id,))
            return cursor.rowcount > 0

    def search(
        self,
        query: str,
        *,
        filters: Mapping[str, str] | None = None,
        limit: int = 10,
    ) -> list[SearchResult]:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        query_terms = list(dict.fromkeys(tokenize(query)))
        if not query_terms:
            return []
        placeholders = ",".join("?" for _ in query_terms)
        with self._connect() as connection:
            document_count = connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
            if document_count == 0:
                return []
            averages = {
                field: average
                for field, average in connection.execute(
                    "SELECT field, AVG(length) FROM field_lengths GROUP BY field"
                )
            }
            document_frequencies = dict(
                connection.execute(
                    f"SELECT term, COUNT(DISTINCT doc_id) FROM postings "
                    f"WHERE term IN ({placeholders}) GROUP BY term",
                    query_terms,
                ).fetchall()
            )
            rows = connection.execute(
                f"SELECT d.doc_id, d.payload, p.term, p.field, p.frequency, fl.length "
                f"FROM documents AS d JOIN postings AS p ON p.doc_id=d.doc_id "
                f"LEFT JOIN field_lengths AS fl ON fl.doc_id=p.doc_id AND fl.field=p.field "
                f"WHERE p.term IN ({placeholders})",
                query_terms,
            ).fetchall()

        candidates: dict[str, dict[str, object]] = {}
        for document_id, payload, term, field, frequency, length in rows:
            candidate = candidates.setdefault(
                document_id,
                {"document_id": document_id, "document": json.loads(payload), "terms": {}, "lengths": {}},
            )
            candidate["terms"][(term, field)] = frequency
            candidate["lengths"][field] = length or 0

        expected_filters = {
            key: value.strip().casefold() for key, value in (filters or {}).items()
        }
        results: list[SearchResult] = []
        normalized_query = " ".join(tokenize(query))
        for candidate in candidates.values():
            document = candidate["document"]
            if any(
                not self._matches(document.get(field), expected)
                for field, expected in expected_filters.items()
            ):
                continue
            matched = tuple(
                term for term in query_terms
                if any((term, field) in candidate["terms"] for field in document)
            )
            score = 0.0
            for term in matched:
                df = document_frequencies[term]
                inverse_frequency = math.log1p(
                    (document_count - df + 0.5) / (df + 0.5)
                )
                for field in document:
                    frequency = candidate["terms"].get((term, field), 0)
                    if not frequency:
                        continue
                    average_length = averages.get(field, 0) or 1.0
                    length = candidate["lengths"].get(field, 0)
                    normalization = 1.2 * (0.25 + 0.75 * length / average_length)
                    saturation = frequency * 2.2 / (frequency + normalization)
                    score += self.field_weights.get(field, 0.35) * inverse_frequency * saturation

            if len(query_terms) > 1:
                phrase_weight = sum(
                    math.log1p(
                        (document_count - document_frequencies[term] + 0.5)
                        / (document_frequencies[term] + 0.5)
                    )
                    for term in matched
                ) / len(query_terms)
                for field, value in document.items():
                    field_terms = tokenize(_field_text(value))
                    contains_phrase = any(
                        field_terms[position : position + len(query_terms)] == query_terms
                        for position in range(len(field_terms) - len(query_terms) + 1)
                    )
                    if contains_phrase:
                        weight = self.field_weights.get(field, 0.35)
                        score += phrase_weight * weight * 1.5
                        if " ".join(field_terms) == normalized_query:
                            score += phrase_weight * weight * 2.0
            results.append(SearchResult(candidate["document_id"], document, score, matched))

        results.sort(key=lambda result: (-result.score, result.document_id))
        return results[:limit]

    @staticmethod
    def _matches(value: object, expected: str) -> bool:
        if isinstance(value, (list, tuple)):
            return any(str(part).strip().casefold() == expected for part in value)
        return str(value).strip().casefold() == expected

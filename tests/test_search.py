import tempfile
import unittest
from pathlib import Path

from eco_logistics_search_index import LogisticsSearchIndex, Shipment


class LogisticsSearchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Path(self.temporary.name) / "shipments.sqlite"
        self.index = LogisticsSearchIndex(self.database)
        self.index.index_shipment(
            Shipment("SHP-100", "Rotterdam", "Lyon", "in transit", ("Antwerp", "Paris"), "Northstar", "rail")
        )
        self.index.index_shipment(
            Shipment("SHP-200", "Rotterdam", "Lyon", "delivered", ("Brussels",), "Roadrunner", "road")
        )
        self.index.index_shipment(
            Shipment("SHP-300", "Oslo", "Bergen", "in transit", ("Trondheim",), "Northstar", "rail")
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_route_stops_are_searchable_and_ranked(self) -> None:
        results = self.index.search("Antwerp Lyon")
        self.assertEqual(results[0].document["shipment_id"], "SHP-100")
        self.assertEqual(set(results[0].matched_terms), {"antwerp", "lyon"})

    def test_filters_and_limit_are_applied(self) -> None:
        results = self.index.search("Rotterdam Lyon", filters={"status": "delivered"}, limit=1)
        self.assertEqual([result.document["shipment_id"] for result in results], ["SHP-200"])

    def test_index_is_persistent_and_updates_existing_shipments(self) -> None:
        reopened = LogisticsSearchIndex(self.database)
        reopened.index_shipment(Shipment("SHP-100", "Rotterdam", "Ghent", "delayed"))
        self.assertEqual(reopened.search("Antwerp"), [])
        self.assertEqual(reopened.search("Ghent")[0].document["shipment_id"], "SHP-100")

    def test_empty_query_and_remove(self) -> None:
        self.assertEqual(self.index.search("---"), [])
        self.assertTrue(self.index.remove_shipment("SHP-300"))
        self.assertFalse(self.index.remove_shipment("SHP-300"))
        self.assertEqual(self.index.search("Trondheim"), [])

    def test_invalid_shipments_and_limits_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            Shipment("", "A", "B", "ready")
        with self.assertRaises(ValueError):
            self.index.search("route", limit=0)


if __name__ == "__main__":
    unittest.main()

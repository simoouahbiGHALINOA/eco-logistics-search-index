"""Run a small shipment lookup example."""

import json
import os
import tempfile

from . import LogisticsSearchIndex, Shipment


def main() -> None:
    descriptor, database = tempfile.mkstemp(suffix=".sqlite")
    os.close(descriptor)
    try:
        index = LogisticsSearchIndex(database)
        index.index_shipment(
            Shipment(
                shipment_id="SHP-1042",
                origin="Rotterdam",
                destination="Lyon",
                route=("Antwerp", "Brussels", "Paris"),
                status="in transit",
                carrier="Northstar Freight",
                mode="rail",
                notes="Temperature-controlled medical supplies",
            )
        )
        for result in index.search("Antwerp Lyon", limit=3):
            print(json.dumps({"shipment": result.document, "score": round(result.score, 3)}))
    finally:
        if os.path.exists(database):
            os.unlink(database)


if __name__ == "__main__":
    main()

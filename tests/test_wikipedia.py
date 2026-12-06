from src.ingest import wikipedia
from src.ingest.wikipedia import batched, fetch_batch


def test_batched_splits_evenly_and_keeps_remainder():
    assert [len(b) for b in batched(list(range(120)), 50)] == [50, 50, 20]


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, payload):
        self.payload = payload

    def get(self, url, params=None):
        return FakeResponse(self.payload)


def test_fetch_batch_maps_redirects_back_to_requested_title():
    payload = {
        "query": {
            "redirects": [{"from": "Old Name", "to": "New Name Rural Municipality"}],
            "pages": [
                {
                    "title": "New Name Rural Municipality",
                    "pageid": 42,
                    "length": 1234,
                    "revisions": [
                        {
                            "timestamp": "2026-01-01T00:00:00Z",
                            "slots": {"main": {"content": "{{Infobox settlement|population_total=5000}}"}},
                        }
                    ],
                }
            ],
        }
    }
    rows = fetch_batch(FakeSession(payload), ["Old Name"])
    assert rows[0]["requested_title"] == "Old Name"
    assert rows[0]["title"] == "New Name Rural Municipality"
    assert rows[0]["length"] == 1234
    assert "population_total" in rows[0]["wikitext"]


def test_module_has_main():
    assert callable(wikipedia.main)

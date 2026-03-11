"""
Unit tests for CDS Search API.
Uses an in-memory SQLite database; Elasticsearch is mocked.
"""

import json
import pytest
from unittest.mock import patch, MagicMock
from app import app, db


@pytest.fixture
def client():
    app.config["TESTING"] = True
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///:memory:"
    with app.app_context():
        db.create_all()
        yield app.test_client()
        db.drop_all()


def mock_es():
    m = MagicMock()
    m.indices.exists.return_value = True
    m.index.return_value = {"result": "created"}
    m.delete.return_value = {"result": "deleted"}
    m.search.return_value = {
        "hits": {
            "total": {"value": 0},
            "hits": [],
        }
    }
    return m


@patch("app.es", new_callable=mock_es)
class TestDocumentCRUD:

    def test_health(self, mock, client):
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.get_json()["status"] == "ok"

    def test_create_document(self, mock, client):
        payload = {
            "title": "Higgs Boson Discovery Analysis",
            "abstract": "A detailed analysis of Higgs Boson detection at LHC.",
            "authors": ["Alice Smith", "Bob Jones"],
            "doc_type": "article",
            "year": 2024,
        }
        resp = client.post("/documents",
                           data=json.dumps(payload),
                           content_type="application/json")
        assert resp.status_code == 201
        data = resp.get_json()
        assert data["title"] == payload["title"]
        assert data["id"] is not None

    def test_create_document_missing_title(self, mock, client):
        resp = client.post("/documents",
                           data=json.dumps({"abstract": "No title here"}),
                           content_type="application/json")
        assert resp.status_code == 400
        assert "errors" in resp.get_json()

    def test_get_document(self, mock, client):
        # Create first
        payload = {"title": "Test Doc", "authors": ["Author A"], "doc_type": "report"}
        create_resp = client.post("/documents",
                                  data=json.dumps(payload),
                                  content_type="application/json")
        doc_id = create_resp.get_json()["id"]

        # Retrieve
        resp = client.get(f"/documents/{doc_id}")
        assert resp.status_code == 200
        assert resp.get_json()["title"] == "Test Doc"

    def test_get_nonexistent_document(self, mock, client):
        resp = client.get("/documents/99999")
        assert resp.status_code == 404

    def test_update_document(self, mock, client):
        payload = {"title": "Original Title", "authors": ["A"], "doc_type": "thesis"}
        doc_id = client.post("/documents",
                             data=json.dumps(payload),
                             content_type="application/json").get_json()["id"]

        update = {"title": "Updated Title", "year": 2025}
        resp = client.put(f"/documents/{doc_id}",
                          data=json.dumps(update),
                          content_type="application/json")
        assert resp.status_code == 200
        assert resp.get_json()["title"] == "Updated Title"

    def test_delete_document(self, mock, client):
        payload = {"title": "To Delete", "authors": [], "doc_type": "dataset"}
        doc_id = client.post("/documents",
                             data=json.dumps(payload),
                             content_type="application/json").get_json()["id"]

        resp = client.delete(f"/documents/{doc_id}")
        assert resp.status_code == 200

        # Confirm deletion
        assert client.get(f"/documents/{doc_id}").status_code == 404

    def test_list_documents_pagination(self, mock, client):
        for i in range(5):
            client.post("/documents",
                        data=json.dumps({"title": f"Doc {i}", "authors": [], "doc_type": "article"}),
                        content_type="application/json")

        resp = client.get("/documents?page=1&per_page=3")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["total"] == 5
        assert len(data["documents"]) == 3

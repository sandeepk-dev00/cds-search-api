"""
CDS Search API — A Flask-based document archive backend
Inspired by CERN Document Server / InvenioRDM architecture.

Features:
  - CRUD for research documents (title, abstract, authors, type, year)
  - PostgreSQL persistence via SQLAlchemy
  - Elasticsearch indexing and full-text search
  - Pagination, filtering by type/year
  - Input validation and structured error responses

Author: Sandeep K
"""

from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from elasticsearch import Elasticsearch
from marshmallow import Schema, fields, ValidationError
import os
import logging

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Configuration ─────────────────────────────────────────────────────────────
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "DATABASE_URL", "postgresql://postgres:password@localhost:5432/cds_archive"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)

ES_HOST = os.getenv("ELASTICSEARCH_URL", "http://localhost:9200")
es = Elasticsearch(ES_HOST)
ES_INDEX = "documents"


# ── Database Model ────────────────────────────────────────────────────────────
class Document(db.Model):
    __tablename__ = "documents"

    id       = db.Column(db.Integer, primary_key=True)
    title    = db.Column(db.String(512), nullable=False)
    abstract = db.Column(db.Text, nullable=True)
    authors  = db.Column(db.ARRAY(db.String), nullable=False, default=[])
    doc_type = db.Column(db.String(64), nullable=False, default="article")
    year     = db.Column(db.Integer, nullable=True)
    doi      = db.Column(db.String(256), nullable=True, unique=True)

    def to_dict(self):
        return {
            "id":       self.id,
            "title":    self.title,
            "abstract": self.abstract,
            "authors":  self.authors,
            "doc_type": self.doc_type,
            "year":     self.year,
            "doi":      self.doi,
        }


# ── Validation Schemas ────────────────────────────────────────────────────────
class DocumentSchema(Schema):
    title    = fields.Str(required=True)
    abstract = fields.Str(load_default=None)
    authors  = fields.List(fields.Str(), load_default=[])
    doc_type = fields.Str(load_default="article")
    year     = fields.Int(load_default=None)
    doi      = fields.Str(load_default=None)


doc_schema = DocumentSchema()


# ── Elasticsearch helpers ─────────────────────────────────────────────────────
def ensure_index():
    """Create Elasticsearch index with mappings if it doesn't exist."""
    if not es.indices.exists(index=ES_INDEX):
        es.indices.create(index=ES_INDEX, body={
            "mappings": {
                "properties": {
                    "title":    {"type": "text", "analyzer": "english"},
                    "abstract": {"type": "text", "analyzer": "english"},
                    "authors":  {"type": "keyword"},
                    "doc_type": {"type": "keyword"},
                    "year":     {"type": "integer"},
                    "doi":      {"type": "keyword"},
                }
            }
        })
        logger.info("Created Elasticsearch index: %s", ES_INDEX)


def index_document(doc: Document):
    """Index or update a document in Elasticsearch."""
    es.index(index=ES_INDEX, id=doc.id, body=doc.to_dict())


def delete_from_index(doc_id: int):
    """Remove a document from the Elasticsearch index."""
    es.delete(index=ES_INDEX, id=doc_id, ignore=[404])


# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200


@app.route("/documents", methods=["POST"])
def create_document():
    """Create a new document and index it."""
    try:
        data = doc_schema.load(request.get_json())
    except ValidationError as err:
        return jsonify({"errors": err.messages}), 400

    doc = Document(**data)
    db.session.add(doc)
    db.session.commit()
    index_document(doc)
    logger.info("Created document id=%d title=%r", doc.id, doc.title)
    return jsonify(doc.to_dict()), 201


@app.route("/documents/<int:doc_id>", methods=["GET"])
def get_document(doc_id):
    """Retrieve a single document by ID."""
    doc = Document.query.get_or_404(doc_id)
    return jsonify(doc.to_dict()), 200


@app.route("/documents/<int:doc_id>", methods=["PUT"])
def update_document(doc_id):
    """Update an existing document."""
    doc = Document.query.get_or_404(doc_id)
    try:
        data = doc_schema.load(request.get_json(), partial=True)
    except ValidationError as err:
        return jsonify({"errors": err.messages}), 400

    for key, value in data.items():
        setattr(doc, key, value)
    db.session.commit()
    index_document(doc)
    return jsonify(doc.to_dict()), 200


@app.route("/documents/<int:doc_id>", methods=["DELETE"])
def delete_document(doc_id):
    """Delete a document from database and search index."""
    doc = Document.query.get_or_404(doc_id)
    db.session.delete(doc)
    db.session.commit()
    delete_from_index(doc_id)
    return jsonify({"message": f"Document {doc_id} deleted"}), 200


@app.route("/documents/search", methods=["GET"])
def search_documents():
    """
    Full-text search over documents using Elasticsearch.

    Query params:
      q        — search query (searches title + abstract)
      doc_type — filter by document type (article, report, thesis, dataset)
      year     — filter by publication year
      page     — page number (default 1)
      size     — results per page (default 10, max 50)
    """
    q        = request.args.get("q", "")
    doc_type = request.args.get("doc_type")
    year     = request.args.get("year", type=int)
    page     = request.args.get("page", 1, type=int)
    size     = min(request.args.get("size", 10, type=int), 50)
    from_    = (page - 1) * size

    must   = []
    filter_ = []

    if q:
        must.append({
            "multi_match": {
                "query":  q,
                "fields": ["title^3", "abstract"],
                "type":   "best_fields",
            }
        })
    else:
        must.append({"match_all": {}})

    if doc_type:
        filter_.append({"term": {"doc_type": doc_type}})
    if year:
        filter_.append({"term": {"year": year}})

    body = {
        "from": from_,
        "size": size,
        "query": {
            "bool": {
                "must":   must,
                "filter": filter_,
            }
        },
        "highlight": {
            "fields": {
                "title":    {},
                "abstract": {"fragment_size": 150},
            }
        },
    }

    result = es.search(index=ES_INDEX, body=body)
    hits   = result["hits"]

    return jsonify({
        "total":   hits["total"]["value"],
        "page":    page,
        "size":    size,
        "results": [
            {
                **hit["_source"],
                "score":     hit["_score"],
                "highlight": hit.get("highlight", {}),
            }
            for hit in hits["hits"]
        ],
    }), 200


@app.route("/documents", methods=["GET"])
def list_documents():
    """List all documents with optional filtering and pagination."""
    page     = request.args.get("page", 1, type=int)
    per_page = min(request.args.get("per_page", 20, type=int), 100)
    doc_type = request.args.get("doc_type")
    year     = request.args.get("year", type=int)

    query = Document.query
    if doc_type:
        query = query.filter_by(doc_type=doc_type)
    if year:
        query = query.filter_by(year=year)

    pagination = query.order_by(Document.id.desc()).paginate(
        page=page, per_page=per_page, error_out=False
    )
    return jsonify({
        "total":     pagination.total,
        "page":      page,
        "per_page":  per_page,
        "documents": [d.to_dict() for d in pagination.items],
    }), 200


# ── App startup ───────────────────────────────────────────────────────────────
if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        ensure_index()
    app.run(debug=True, port=5000)

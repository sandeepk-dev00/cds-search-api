# cds-search-api

A Flask-based REST API for archiving and searching research documents — inspired by the CERN Document Server (CDS) and the [InvenioRDM](https://inveniosoftware.org/products/rdm/) open-source repository framework.

## Features

- **CRUD** for research documents (articles, theses, datasets, reports)
- **Full-text search** via Elasticsearch with relevance ranking and highlighted snippets
- **Filtering** by document type and publication year
- **Pagination** on all list endpoints
- **PostgreSQL** persistence with SQLAlchemy ORM
- **Docker Compose** for one-command local setup
- **GitHub Actions CI** with automated tests and lint

## Tech Stack

| Layer       | Technology                        |
|-------------|-----------------------------------|
| Backend     | Python 3.12, Flask 3              |
| Database    | PostgreSQL 16, SQLAlchemy         |
| Search      | Elasticsearch 8                   |
| Validation  | Marshmallow                       |
| Containers  | Docker, Docker Compose            |
| CI          | GitHub Actions                    |

## Quick Start

```bash
# Clone and start all services
git clone https://github.com/YOUR_USERNAME/cds-search-api.git
cd cds-search-api
docker-compose up --build
```

The API will be available at `http://localhost:5000`.

## API Reference

### Health
```
GET /health
```

### Documents

| Method | Endpoint                  | Description                        |
|--------|---------------------------|------------------------------------|
| POST   | `/documents`              | Create a new document              |
| GET    | `/documents`              | List documents (paginated)         |
| GET    | `/documents/<id>`         | Get a document by ID               |
| PUT    | `/documents/<id>`         | Update a document                  |
| DELETE | `/documents/<id>`         | Delete a document                  |
| GET    | `/documents/search?q=...` | Full-text search via Elasticsearch |

### Example: Create a document

```bash
curl -X POST http://localhost:5000/documents \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Observation of the Higgs Boson",
    "abstract": "We report the observation of a new boson at the LHC.",
    "authors": ["ATLAS Collaboration", "CMS Collaboration"],
    "doc_type": "article",
    "year": 2012,
    "doi": "10.1016/j.physletb.2012.08.021"
  }'
```

### Example: Search

```bash
curl "http://localhost:5000/documents/search?q=higgs+boson&doc_type=article&page=1&size=5"
```

## Running Tests

```bash
pip install -r requirements.txt pytest
pytest tests/ -v
```

## Project Structure

```
cds-search-api/
├── app.py                  # Main Flask application
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── tests/
│   └── test_app.py         # Unit tests (SQLite + mocked ES)
└── .github/
    └── workflows/
        └── ci.yml          # GitHub Actions CI pipeline
```

## Relation to InvenioRDM

This project mirrors the architectural patterns used in [InvenioRDM](https://github.com/inveniosoftware/invenio-app-rdm) — Python/Flask backend, Elasticsearch for search and indexing, PostgreSQL for persistence, and Docker for local development. It was built as a learning exercise and portfolio demonstration of these technologies.

## License

MIT

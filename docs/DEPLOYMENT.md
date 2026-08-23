# Deployment

## Local

```powershell
Copy-Item .env.example .env
# Set MISTRAL_API_KEY in .env.
# For local Qdrant v1.19.0, keep QDRANT_URL=http://localhost:6333 when running Python directly.
# For Qdrant Cloud, set QDRANT_URL to the HTTPS cluster URL and set QDRANT_API_KEY.
python -m pip install -r requirements.txt
docker compose up qdrant -d
python scripts/ingest.py
uvicorn app.main:app --reload
```

Open `http://localhost:8000`. The first startup also ingests the pack automatically when the database is empty.

## Docker

```powershell
$env:MISTRAL_API_KEY="your-mistral-key"
docker compose up --build
```

## Production path

Build the included image and deploy it to Render, Railway, Fly.io, Azure Container Apps, or an equivalent container service. Set `DATABASE_URL` to PostgreSQL, `QDRANT_URL` to Qdrant Cloud, `QDRANT_API_KEY`, and `MISTRAL_API_KEY`; run the ingestion job once before serving traffic; configure `CORS_ORIGINS`; and replace mock authentication before exposing customer data. No hosted URL is fabricated because deployment credentials and infrastructure were not supplied.

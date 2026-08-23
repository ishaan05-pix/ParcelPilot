setup:
	python -m pip install -r requirements.txt
ingest:
	python scripts/ingest.py
dev:
	uvicorn app.main:app --reload
test:
	pytest -q
evaluate:
	python scripts/evaluate.py


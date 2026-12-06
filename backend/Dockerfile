FROM python:3.14-slim

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends build-essential libpq-dev && rm -rf /var/lib/apt/lists/*
COPY backend/pyproject.toml .
COPY backend/app ./app
RUN pip install --no-cache-dir .
COPY backend/alembic.ini ./alembic.ini
COPY backend/alembic ./alembic
COPY sample-data ./sample-data
COPY scripts ./scripts

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && if [ \"${PUBLIC_DEMO_READ_ONLY:-false}\" = \"true\" ]; then python scripts/seed_demo.py; fi && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]


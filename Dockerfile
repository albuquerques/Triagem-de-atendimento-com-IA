FROM node:24-slim AS telas

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build


FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /projeto

COPY pyproject.toml alembic.ini ./
COPY app/ app/
COPY tests/ tests/

RUN python -m pip install --no-cache-dir '.[dev]'

# A API serve estas telas no mesmo endereço das rotas JSON.
COPY --from=telas /frontend/dist frontend/dist

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

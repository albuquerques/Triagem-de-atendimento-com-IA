FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /projeto

COPY pyproject.toml alembic.ini ./
COPY app/ app/
COPY tests/ tests/

RUN python -m pip install --no-cache-dir '.[dev]'

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Copy source before install: setuptools needs the app package to build the wheel.
COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-cache-dir .

# Alembic reads these at runtime; they are not part of the installed wheel.
COPY alembic.ini ./
COPY migrations ./migrations

EXPOSE 8001

CMD ["python", "-m", "app"]

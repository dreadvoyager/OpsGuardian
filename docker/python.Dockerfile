FROM python:3.13.7-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN groupadd --system --gid 10001 opsguardian \
    && useradd --system --uid 10001 --gid opsguardian --home-dir /nonexistent opsguardian

WORKDIR /app
COPY pyproject.toml README.md alembic.ini ./
COPY apps ./apps
COPY services ./services
RUN python -m pip install --no-cache-dir .

USER 10001:10001

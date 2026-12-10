FROM python:3.12-slim

LABEL org.opencontainers.image.title="CivicPulse Analytics"
LABEL org.opencontainers.image.description="Data Foundation and Service Analytics"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY requirements.txt .

RUN python -m pip install -r requirements.txt

RUN groupadd --system appgroup && \
    useradd --system --gid appgroup appuser

COPY . .

USER appuser

CMD ["python", "-m", "pipeline"]
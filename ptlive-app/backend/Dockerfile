FROM python:3.12-slim-bookworm

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/backend:/app \
    PTLIVE_APP_ROOT=/app/ptlive-app \
    PIP_DEFAULT_TIMEOUT=300

COPY ptlive-app/backend/requirements.txt ./backend/
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY ptlive-app/backend/ptlive ./backend/ptlive
COPY ptlive-app/db ./db

COPY ptlive-app/backend/docker-entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh

WORKDIR /app/backend

ENTRYPOINT ["/entrypoint.sh"]
CMD ["python", "-m", "ptlive.api"]

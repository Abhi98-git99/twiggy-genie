FROM python:3.12-slim
WORKDIR /srv

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
COPY data ./data

RUN useradd --create-home genie
USER genie

EXPOSE 8000
# Render sets PORT. One process: rate limits and the catalogue cache live in memory.
CMD ["python", "-m", "app"]

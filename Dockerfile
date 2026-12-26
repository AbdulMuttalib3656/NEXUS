FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
RUN git config --system user.name "NEXUS Bot" && git config --system user.email "nexus@example.com"
COPY pyproject.toml uv.lock README.md ./
COPY app ./app
COPY frontend ./frontend
COPY demo/catalog ./demo/catalog
COPY scripts/setup_demo_repos.py ./scripts/setup_demo_repos.py
RUN pip install --no-cache-dir . pytest \
    && python scripts/setup_demo_repos.py \
    && mkdir -p /app/data /app/builds \
    && useradd -m nexus \
    && chown -R nexus /app
USER nexus
EXPOSE 8000
HEALTHCHECK CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://localhost:{os.getenv(\"PORT\",\"8000\")}/api/v1/health/ready')" || exit 1
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

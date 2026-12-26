# Deployment guide

NEXUS is a single FastAPI service. It needs Docker on the host, because it starts
sandbox containers for the code the agents write.

## 1. Environment

Create `.env` next to `docker-compose.yml`:

```
GROQ_API_KEY=...            # LLM provider key
NEXUS_API_KEY=...           # long random string; the dashboard asks for it once
DATABASE_URL=sqlite:///data/nexus.db
NEXUS_CORS_ORIGINS=https://nexus.example.com
GITHUB_TOKEN=...            # optional, only for "open PR on release"
```

Generate a key with `python -c "import secrets;print(secrets.token_urlsafe(32))"`.
Never commit `.env`.

## 2. Run on a VM (recommended)

Any Linux VM with 2 vCPU and 4 GB RAM works (AWS EC2, GCP, DigitalOcean, Azure).

```bash
sudo apt install -y docker.io docker-compose-plugin git
git clone https://github.com/<you>/NEXUS.git && cd NEXUS
nano .env                       # fill in values from step 1
docker compose up -d --build
curl http://localhost:8000/api/v1/health/ready
```

The compose file mounts `/var/run/docker.sock` so NEXUS can start sandbox
containers. The container user must be able to read the socket: if you see
"permission denied", add `group_add: ["<docker gid>"]` to the service, getting the
gid from `getent group docker`. Only run it on a host you control.

## 3. HTTPS

Put a reverse proxy in front of it. With Caddy:

```
nexus.example.com {
    reverse_proxy localhost:8000
}
```

Caddy gets the TLS certificate automatically. Then set `NEXUS_CORS_ORIGINS` to
the https URL.

## 4. Operations

- **Logs:** `docker compose logs -f nexus` (structured JSON, secrets redacted).
- **Update:** `git pull && docker compose up -d --build`.
- **Data:** mission records live in `data/`. Back up that folder.
- **Health check:** `/api/v1/health/ready` reports Docker and LLM status.

## Why not serverless (Vercel, Lambda, Cloud Run)?

Missions run for minutes and need to start Docker containers. Serverless
platforms don't allow either, so use a VM or a container host with Docker access.

## 5. Free container PaaS (Render, no Docker socket)

If you want a quick $0 demo deployment without a credit card, `render.yaml`
deploys the `Dockerfile` on Render's Free Web Service (`PORT` bound
automatically, demo repos built into the image). Without `/var/run/docker.sock`,
sandboxed Docker isolation is disabled (`container_used: false`) and tests run
via local subprocess fallback inside the service container.

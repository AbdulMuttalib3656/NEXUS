# 03 — Hardware Specification

## 1. Minimum Development Machine

- 4-core CPU (x86_64 or ARM64)
- 8 GB RAM
- 20 GB free disk space
- Docker Engine (or Docker Desktop) installed
- Stable internet connection (for LLM API calls)

## 2. Recommended Development Machine

- 8-core CPU
- 16 GB RAM
- 40+ GB free disk space (SSD)
- Docker with at least 4 GB allocated to its VM (Windows/Mac)

## 3. CPU Requirements

No GPU-bound compute is required. CPU is used for: FastAPI backend, PostgreSQL, Docker containers running pytest/build steps, and lightweight orchestration logic. 4 cores is a practical minimum to run the backend, one execution container, and the database concurrently without severe contention.

## 4. RAM Requirements

- PostgreSQL: ~200–500 MB idle
- FastAPI backend: ~100–300 MB
- Each Docker execution container: 256 MB–1 GB depending on mission (configurable limit, see `24-docker-execution-specification.md`)
- Frontend dev server (if run locally): ~200–400 MB

8 GB is workable for sequential mission execution; 16 GB is recommended if running the dashboard, backend, DB, and a benchmark loop concurrently.

## 5. Storage Requirements

- Docker images (base Python/Node images, etc.): 2–5 GB
- Repository checkouts for benchmark missions: a few hundred MB, scales with benchmark size
- PostgreSQL data directory: grows with trajectory history; V1 (15–20 missions) is expected to stay well under 1 GB (ASSUMPTION, to be confirmed once real trajectories exist)

## 6. Docker Requirements

- Docker Engine 24+ or Docker Desktop equivalent
- Docker Compose v2
- Ability to set per-container CPU/memory limits (required — see `24-docker-execution-specification.md`)

## 7. Network Requirements

- Outbound HTTPS to the LLM provider (Groq initially)
- Outbound HTTPS to package registries during container builds (PyPI, npm, etc.) unless images are pre-built
- No inbound network requirements beyond local dev ports (API, DB, frontend)

## 8. GPU Requirements

**None.** NEXUS must NOT require GPU training or local model inference in V1. This is a hard constraint from the product requirements (see `01-product-requirements.md` §9, NFR2).

## 9. Local vs API Inference

LLM inference uses an external API (Groq) exclusively in V1. Local/self-hosted inference is a future extension, not in scope (see `01-product-requirements.md` §17 Out-of-Scope).

## 10. Development Environment

- OS: Linux, macOS, or Windows (with WSL2 recommended for Docker performance) — ASSUMPTION based on user's stated Windows-primary environment; WSL2 noted as recommended, not required.
- Python 3.11+
- Node.js 20+ (frontend)
- Git 2.40+

## 11. Benchmark Execution Requirements

Running the full V1 benchmark (15–20 missions) sequentially on the recommended machine is expected to complete within a single working session; exact duration depends on LLM latency and mission complexity and is not claimed in advance (OPEN QUESTION until measured).

## 12. Resource Monitoring

The Docker execution layer must record CPU/memory/duration per container run as part of evidence collection (see `22-observability-specification.md`). This is required for reproducibility and for detecting resource-exhaustion failures (see `08-security-specification.md` §17).

## 13. Scaling Considerations

V1 is designed for single-machine, sequential-or-lightly-parallel execution. Horizontal scaling (parallel benchmark runners, distributed execution) is explicitly out of scope for V1 (see Non-Goals, `01-product-requirements.md` §17) and would be a V2+ consideration if benchmark size grows to 50–100 missions and sequential runtime becomes impractical (OPEN QUESTION, revisit in Phase 7).

# Local image for the gateway and the workers, built for the host CPU.
#
# The PDF sandbox (src/adapters/driven/catalog_ingestion/sandbox_runner.py) adds an x86_64-only
# seccomp filter. It cannot be installed on an ARM Mac, natively or under x86 emulation (tested:
# prctl is refused under emulation too), so docker-compose.yml sets QUOTATION_SANDBOX_ALLOW_NO_SECCOMP=1,
# the code's documented opt-out for ARM development hosts. Parsing still runs in a separate process
# with resource limits and a scrubbed environment, but without the network/exec syscall block.
# Cloud deployments run on x86_64 and keep the filter.

# --- web app -----------------------------------------------------------------------------------
FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# --- python runtime ----------------------------------------------------------------------------
FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
# WeasyPrint (proposal PDFs) needs Pango/HarfBuzz and fonts.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 libharfbuzz0b \
        libfontconfig1 fonts-dejavu-core shared-mime-info \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11.19 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv export --frozen --no-emit-project --no-hashes -o /tmp/requirements.txt \
    && uv pip install --system -r /tmp/requirements.txt \
    && rm /tmp/requirements.txt
COPY src/ ./src/
COPY sidecars/ ./sidecars/
COPY clients/ ./clients/
COPY cartridges/ ./cartridges/
COPY migrations/ ./migrations/
COPY --from=web /web/dist /app/static_dist
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
USER 10001
EXPOSE 8080
CMD ["uvicorn", "src.adapters.driving.web_api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080"]

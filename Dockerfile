# syntax=docker/dockerfile:1
# The gate in a container (`make up`): Python 3.12 and the environment from uv.lock.
#
# The model is not in here. Ollama runs natively on the host (CLAUDE.md rule 4) and the
# container reaches it at OLLAMA_HOST. The default, host.docker.internal, is the one the
# course's labs/lab17/agent_common.py already uses. `make up` maps it to the host on Linux.
#
# A network behind a TLS-inspecting proxy passes its CA as a build secret:
#   docker build --secret id=ca,src=/path/to/ca.pem -t agentgate:local .
#
# Both images are pinned by digest (index digests, so they cover amd64 and arm64).

# GNU make from the full image of the same Debian release. It links only libc, so the
# slim image needs no apt mirror. An air-gapped network may mirror PyPI and nothing else.
FROM python:3.12-bookworm@sha256:d1f53c761efb83cc3c238a8ee02e85384c7482f2b282fcbc817e5a38e3d55cd7 AS tools

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
COPY --from=tools /usr/bin/make /usr/bin/make

# uv at the version the clean-clone drill used (reports/drill/).
RUN --mount=type=secret,id=ca \
    if [ -f /run/secrets/ca ]; then export PIP_CERT=/run/secrets/ca; fi; \
    pip install --no-cache-dir uv==0.11.32

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1

WORKDIR /app

# Dependencies first, so a code change does not reinstall them. --frozen: uv.lock is
# the only source of versions, and a stale lock fails the build. uv's download cache is
# a build cache mount, so it stays out of the image.
COPY pyproject.toml uv.lock ./
RUN --mount=type=secret,id=ca --mount=type=cache,target=/root/.cache/uv \
    if [ -f /run/secrets/ca ]; then export SSL_CERT_FILE=/run/secrets/ca; fi; \
    uv sync --frozen --no-install-project

COPY . .
RUN --mount=type=secret,id=ca --mount=type=cache,target=/root/.cache/uv \
    if [ -f /run/secrets/ca ]; then export SSL_CERT_FILE=/run/secrets/ca; fi; \
    uv sync --frozen

# At run time nothing is installed: `uv run` uses /opt/venv as built. Any user id can
# run the image, so `make in-docker` writes host files as the host's user.
ENV UV_NO_SYNC=1 \
    UV_CACHE_DIR=/tmp/uv-cache \
    PYTEST_ADDOPTS="-p no:cacheprovider" \
    HOME=/tmp \
    OLLAMA_HOST=http://host.docker.internal:11434 \
    OLLAMA_NO_CLOUD=1

USER 1000:1000
CMD ["make", "gate"]

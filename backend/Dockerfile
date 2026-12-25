# syntax=docker/dockerfile:1
# Owned by house-template-fastapi. The API image, following uv's Docker guide
# (https://docs.astral.sh/uv/guides/integration/docker/): dependencies and the app are installed
# into a virtualenv from the lockfile in a build stage, and only that virtualenv, the migrations
# and pyproject.toml (which holds the FastAPI and Alembic settings) reach the final image. It runs
# as a non-root user. Base images are pinned by digest; Dependabot updates them.

FROM ghcr.io/astral-sh/uv:0.13.5@sha256:32a7bb39b496babbd997b0a39a4d66c126bdaf5661b302bf6f06abda8deca6ff AS uv

FROM python:3.14-slim-trixie@sha256:35caba83af2fe6da9a5d922f9b0156f21d1246a48278c58a08bd253303ba42e8 AS build
COPY --from=uv /uv /bin/uv
# Bytecode compiled at build time (the final image can't write it as a non-root user); the
# image's own Python, never a downloaded one; no dev dependencies.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0 \
    UV_NO_DEV=1
WORKDIR /app
# Dependencies first, in their own layer: it is rebuilt only when the lockfile changes.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-editable --extra db --extra maf
COPY . /app
# --no-editable: the app is installed into the virtualenv, so the source isn't needed at runtime.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-editable --extra db --extra maf

# The model that searches guides by meaning (app/guides/vectors.py, issue #437): bge-small-en-v1.5
# (MIT), as the ONNX files fastembed 0.10.0 names for it, at one revision, each checked against its
# checksum (https://docs.docker.com/reference/dockerfile/#add---checksum). The running app never
# downloads it. `make guide-model` writes these files to backend/models/ for a source checkout.
FROM scratch AS guide-model
ADD --checksum=sha256:13582bcf2effc85b7bf3d3f5532e686bc1c9ce86bb009d10f0ec33cbe92299dd --chmod=444 https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q/resolve/aa8f8b060edb00e03bfdd08813a2949946c8ba55/config.json /
ADD --checksum=sha256:51f1bd0addd6e859e42c2c8021a5e5461385bb676a649f4b269aa445449f2431 --chmod=444 https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q/resolve/aa8f8b060edb00e03bfdd08813a2949946c8ba55/model_optimized.onnx /
ADD --checksum=sha256:5d5b662e421ea9fac075174bb0688ee0d9431699900b90662acd44b2a350503a --chmod=444 https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q/resolve/aa8f8b060edb00e03bfdd08813a2949946c8ba55/special_tokens_map.json /
ADD --checksum=sha256:d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66 --chmod=444 https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q/resolve/aa8f8b060edb00e03bfdd08813a2949946c8ba55/tokenizer.json /
ADD --checksum=sha256:0b29c7bfc889e53b36d9dd3e686dd4300f6525110eaa98c76a5dafceb2029f53 --chmod=444 https://huggingface.co/Qdrant/bge-small-en-v1.5-onnx-Q/resolve/aa8f8b060edb00e03bfdd08813a2949946c8ba55/tokenizer_config.json /

FROM python:3.14-slim-trixie@sha256:35caba83af2fe6da9a5d922f9b0156f21d1246a48278c58a08bd253303ba42e8
RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY pyproject.toml /app/pyproject.toml
COPY migrations /app/migrations
# The shared sample files (schemas/samples), from the named build context `samples` (compose.yaml's
# additional_contexts, or `docker build --build-context samples=../schemas/samples .`). Layover
# addition to a template-owned file.
COPY --from=samples . /app/schemas/samples
COPY --from=guide-model / /app/models/bge-small-en-v1.5
# UVICORN_* set uvicorn's options. On SIGTERM it stops accepting connections and gives requests
# in flight this long to finish: keep it under the platform's grace period (30 s on Kubernetes)
# and above LLM_TIMEOUT_SECONDS for answers worth finishing. FORWARDED_ALLOW_IPS: the proxies
# whose X-Forwarded-* headers to trust; set it to the load balancer's addresses.
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    SAMPLES_DIR=/app/schemas/samples \
    GUIDE_MODEL_DIR=/app/models/bge-small-en-v1.5 \
    LOG_JSON=true \
    UVICORN_TIMEOUT_GRACEFUL_SHUTDOWN=25 \
    FORWARDED_ALLOW_IPS=127.0.0.1
USER 10001:10001
EXPOSE 8000
# One process per container: scale with replicas. Migrations run separately (`alembic upgrade
# heads`, the compose file's migrate service), never at start-up in every replica. It runs uvicorn
# directly rather than `fastapi run`: its options (graceful shutdown) come from UVICORN_*, and the
# app writes the access log itself as JSON.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

ARG DEPS_BASE=base
FROM ghcr.io/astral-sh/uv:python3.12-trixie-slim@sha256:fd279291e8bc9a27f105c097ecb4827625ef874b142a214bad13304dbeaaab91 AS base
# Security updates newer than the pinned base. The application runs from /opt/venv, not system pip.
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip
FROM ${DEPS_BASE} AS deps
WORKDIR /workspace
ENV UV_PROJECT_ENVIRONMENT=/opt/venv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-cache && uv pip check --python /opt/venv/bin/python

FROM base AS model
WORKDIR /srv
COPY --from=deps /opt/venv /opt/venv
COPY app/ app/
COPY artifacts/horizon/ artifacts/horizon/
RUN /opt/venv/bin/python -m app.detection.onnx

FROM base AS runtime
WORKDIR /srv
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    UNLEAK_ENV=production OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
COPY --from=deps /opt/venv /opt/venv
COPY app/ app/
COPY alembic/ alembic/
COPY alembic.ini production.py ./
COPY --from=model /srv/artifacts/horizon/tokenizer.json /srv/artifacts/horizon/model_quantized.ort* artifacts/horizon/
USER 10001:10001
RUN python -c "import en_core_web_sm; from app.detection.onnx import load_horizon; en_core_web_sm.load(); load_horizon()"
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --retries=3 CMD ["python","production.py","probe"]
ENTRYPOINT ["python","production.py"]
CMD ["serve"]

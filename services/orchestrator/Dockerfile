# Build context: repository root (needs packages/harmony_core)
FROM python:3.12-slim AS build
WORKDIR /src
COPY packages/harmony_core packages/harmony_core
COPY services/orchestrator services/orchestrator
RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --no-cache-dir packages/harmony_core services/orchestrator

FROM python:3.12-slim
RUN useradd --system --create-home harmony
COPY --from=build /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    HARMONY_HEARTBEAT_FILE=/tmp/orchestrator-alive
USER harmony
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD test -f /tmp/orchestrator-alive
CMD ["python", "-m", "orchestrator.main"]

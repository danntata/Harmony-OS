# Build context: repository root (needs packages/harmony_core)
FROM python:3.12-slim AS build
WORKDIR /src
COPY packages/harmony_core packages/harmony_core
COPY services/tradingagents services/tradingagents
RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --no-cache-dir packages/harmony_core services/tradingagents

FROM python:3.12-slim
RUN useradd --system --create-home harmony
COPY --from=build /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH \
    HARMONY_HEARTBEAT_FILE=/tmp/tradingagents-alive
USER harmony
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
  CMD test -f /tmp/tradingagents-alive
CMD ["python", "-m", "tradingagents_adapter.main"]

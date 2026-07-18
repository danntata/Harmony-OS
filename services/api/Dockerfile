# Build context: repository root (needs packages/harmony_core)
FROM python:3.12-slim AS build
WORKDIR /src
COPY packages/harmony_core packages/harmony_core
COPY services/api services/api
RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --no-cache-dir packages/harmony_core services/api

FROM python:3.12-slim
RUN useradd --system --create-home harmony
COPY --from=build /opt/venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
# Seed the secrets mount point with harmony ownership so the fresh named
# volume inherits it (Docker copies dir ownership into an empty volume).
RUN mkdir -p /secrets && chown harmony:harmony /secrets
ENV HARMONY_SECRETS_DIR=/secrets
USER harmony
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

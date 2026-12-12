# syntax=docker/dockerfile:1
# The kitchen API with its web frontend, for a test deploy. The database is a
# seeded SQLite file inside the image: every restart starts from the seed.
#   (cd web/kitchen && npm ci && npm run build)
#   docker build --platform linux/amd64 -t dinner-orders .
ARG SERVER=romaninsh/vantage-server:1.20

FROM --platform=$BUILDPLATFORM debian:bookworm-slim AS seed
RUN apt-get update && apt-get install -y --no-install-recommends sqlite3 && rm -rf /var/lib/apt/lists/*
COPY ingress.sh /seed/ingress.sh
RUN sh /seed/ingress.sh

FROM ${SERVER}
COPY application.yaml /app/project/application.yaml
COPY datasource /app/project/datasource
COPY table /app/project/table
COPY api /app/project/api
COPY action /app/project/action
COPY workflow /app/project/workflow
COPY provider /app/project/provider
COPY --from=seed --chown=vantage:vantage /seed/data /app/project/data
COPY web/kitchen/dist /app/web
ENV VANTAGE_API=kitchen
CMD ["--static", "/app/web"]

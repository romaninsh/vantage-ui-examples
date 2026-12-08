# syntax=docker/dockerfile:1
# The `tickets` API with its web frontend on vantage-server, plus ImageMagick, which
# scripts/thumbnail runs as a local process here (no docker in the cloud).
#   docker build --platform linux/amd64 -t tickets .
# deploy/README.md has the run and the Cloud Run steps.
ARG WEB_DEV=romaninsh/vantage-web-dev:1.16
ARG SERVER=romaninsh/vantage-server:1.16.6

# The built site is plain files, so this stage runs natively whatever the target.
FROM --platform=$BUILDPLATFORM ${WEB_DEV} AS web
COPY --chown=node:node web/tickets /app
RUN node /opt/vantage/entrypoint/main.mjs build --out /app/out

FROM ${SERVER}
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends imagemagick \
 && rm -rf /var/lib/apt/lists/*
USER vantage
COPY application.yaml /app/project/application.yaml
COPY datasource /app/project/datasource
COPY table /app/project/table
COPY api /app/project/api
COPY action /app/project/action
COPY lib /app/project/lib
COPY scripts /app/project/scripts
COPY assets /app/project/assets
COPY --from=web /app/out /app/web
ENV VANTAGE_API=tickets
CMD ["--static", "/app/web"]

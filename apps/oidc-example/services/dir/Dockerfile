ARG SERVER=romaninsh/vantage-server:1.21.0
FROM ${SERVER}
COPY --chmod=0755 entrypoint.sh /usr/local/bin/entrypoint.sh
COPY application.yaml /app/project/application.yaml
COPY datasource /app/project/datasource
COPY table /app/project/table
COPY api /app/project/api
COPY action /app/project/action
COPY lib /app/project/lib
ENV VANTAGE_PROFILE=compose
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]

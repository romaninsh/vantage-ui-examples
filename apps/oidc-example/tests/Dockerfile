FROM python:3.12-slim
RUN pip install --no-cache-dir uv
WORKDIR /tests
COPY pyproject.toml .
RUN uv pip install --system -r pyproject.toml
COPY . .
CMD ["pytest"]

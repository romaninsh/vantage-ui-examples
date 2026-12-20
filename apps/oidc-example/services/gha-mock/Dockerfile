FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
COPY gha_mock.py /app/gha_mock.py
USER 65532:65532
CMD ["python", "/app/gha_mock.py"]

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt
# The pods' token volumes mount here (compose.yaml). Docker fills an empty named volume from the
# image's directory, ownership included, so the projector (uid 65532) can write into them.
RUN mkdir -p /projected/dir/dir-0 /projected/peak/peak-0 /projected/sales/sales-0 /projected/rogue/rogue-0 \
 && chown -R 65532:65532 /projected \
 && chmod 0755 /projected/*/*
COPY kube_mock.py /app/kube_mock.py
USER 65532:65532
CMD ["python", "/app/kube_mock.py"]

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 COMPLIANCEIQ_DATA_DIR=/var/lib/complianceiq
WORKDIR /srv/backend
COPY backend/requirements.txt backend/requirements-embeddings.txt backend/requirements-workflow.txt /srv/requirements/
COPY backend/app ./app
COPY fixtures /srv/fixtures
RUN --mount=type=secret,id=build_ca,target=/tmp/build-ca.crt \
    if [ -s /tmp/build-ca.crt ]; then export PIP_CERT=/tmp/build-ca.crt; fi \
    && pip install --no-cache-dir \
        -r /srv/requirements/requirements.txt \
        -r /srv/requirements/requirements-embeddings.txt \
        -r /srv/requirements/requirements-workflow.txt \
    && useradd --system --uid 10001 app \
    && chown -R app:app /srv/backend /srv/fixtures \
    && install -d -o app -g app /var/lib/complianceiq
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

FROM python:3.11-slim-bookworm
ENV CMAKE_BUILD_PARALLEL_LEVEL=4 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PORT=8000 APP_ENV=production PYTHONPATH=/app
ARG INSTALL_OCR_RUNTIME=false
ARG INSTALL_LLM_RUNTIME=false
WORKDIR /app
COPY requirements.lock requirements-ocr-runtime.lock requirements-llm-runtime.lock ./
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng build-essential cmake ninja-build libcairo2 libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libgdk-pixbuf-2.0-0 libffi8 libgomp1 shared-mime-info tzdata fonts-dejavu-core \
 && python -m pip install --upgrade pip \
 && pip install --require-hashes -r requirements.lock \
 && if [ "$INSTALL_LLM_RUNTIME" = "true" ]; then CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_OPENMP=ON" pip install --require-hashes -r requirements-llm-runtime.lock; else echo "Skipping optional llama.cpp runtime"; fi \
 && if [ "$INSTALL_OCR_RUNTIME" = "true" ]; then pip install --require-hashes --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-ocr-runtime.lock; else echo "Skipping optional TrOCR/PyTorch runtime"; fi \
 && apt-get purge -y --auto-remove build-essential cmake ninja-build \
 && rm -rf /var/lib/apt/lists/*
COPY app ./app
COPY static ./static
COPY templates ./templates
COPY migrations ./migrations
COPY scripts/migrate.py scripts/seed.py ./scripts/
COPY README.md DESIGN.md ./
COPY docker-entrypoint.sh ./docker-entrypoint.sh
RUN chmod 755 ./docker-entrypoint.sh
RUN useradd --system --uid 10001 --create-home appuser && mkdir -p /data/uploads /models && chown -R appuser:appuser /app /data /models
USER appuser
EXPOSE 8000
ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*' --workers 1"]

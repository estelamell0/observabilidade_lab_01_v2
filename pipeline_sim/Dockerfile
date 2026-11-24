FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir \
    opentelemetry-api \
    opentelemetry-sdk \
    opentelemetry-exporter-otlp-proto-grpc

COPY simulate_pipeline.py .

ENTRYPOINT ["python", "simulate_pipeline.py"]

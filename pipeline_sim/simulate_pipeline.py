"""Simulador efemero de esteira CI/CD para o Lab 01 (Aulas 01 a 03)."""

import os
import random
import time

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.metrics import Counter, Histogram, MeterProvider, UpDownCounter
from opentelemetry.sdk.metrics.export import (
    AggregationTemporality,
    PeriodicExportingMetricReader,
)
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import Status, StatusCode


def main() -> None:
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://otel-collector:4317")
    mode = os.getenv("SIMULATE", "ok").strip().lower()
    run_id = f"run-{random.randint(1000, 9999)}"

    resource = Resource.create(
        {
            "service.name": "ci-pipeline",
            "service.instance.id": "pipeline-runner-01",
            "cicd.pipeline.name": "pagamentos-api",
        }
    )

    tracer_provider = TracerProvider(resource=resource)
    tracer_provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
    )
    trace.set_tracer_provider(tracer_provider)

    metric_reader = PeriodicExportingMetricReader(
        OTLPMetricExporter(
            endpoint=endpoint,
            insecure=True,
            preferred_temporality={
                Counter: AggregationTemporality.DELTA,
                Histogram: AggregationTemporality.DELTA,
                UpDownCounter: AggregationTemporality.DELTA,
            },
        ),
        export_interval_millis=1000,
    )
    meter_provider = MeterProvider(resource=resource, metric_readers=[metric_reader])
    metrics.set_meter_provider(meter_provider)

    tracer = trace.get_tracer("lab01.pipeline")
    meter = metrics.get_meter("lab01.pipeline")

    runs_counter = meter.create_counter("pipeline_runs", description="Total de execucoes")
    duration_hist = meter.create_histogram(
        "pipeline_duration_seconds", unit="s", description="Duracao da esteira"
    )
    findings_gauge = meter.create_up_down_counter(
        "gate_findings", description="Findings abertos por gate"
    )
    deploy_counter = meter.create_counter("deploy", description="Total de deploys")

    start_time = time.monotonic()
    with tracer.start_as_current_span("pipeline.run") as root_span:
        root_span.set_attribute("ci.pipeline.id", run_id)
        root_span.set_attribute("vcs.ref.head.name", "main")
        # Atributos sensiveis intencionais para validar o scrubbing no OTel Collector
        root_span.set_attribute("ci.token", "ghp_segredo_lab01")
        root_span.set_attribute("user.email", "ana@empresa.com")

        trace_id_hex = format(root_span.get_span_context().trace_id, "032x")

        if mode != "bypass":
            with tracer.start_as_current_span("sast-scan") as sast_span:
                sast_span.set_attribute("gate.name", "sast")
                time.sleep(0.2)
                sast_span.set_attribute("gate.result", "pass")

            with tracer.start_as_current_span("sca-scan") as sca_span:
                sca_span.set_attribute("gate.name", "sca")
                time.sleep(0.3 if mode != "fail" else 0.6)
                if mode == "fail":
                    sca_span.set_attribute("gate.result", "fail")
                    sca_span.set_attribute("gate.findings.critical", 2)
                    sca_span.add_event("gate.failed", {"reason": "CVE critico"})
                    sca_span.set_status(Status(StatusCode.ERROR))
                    root_span.set_status(Status(StatusCode.ERROR))
                else:
                    sca_span.set_attribute("gate.result", "pass")
                    sca_span.set_attribute("gate.findings.critical", 0)

        if mode != "fail":
            with tracer.start_as_current_span("deploy-prod") as deploy_span:
                deploy_span.set_attribute("deploy.env", "prod")
                time.sleep(0.2)

        elapsed = round(time.monotonic() - start_time, 3)
        status_label = "failed" if mode == "fail" else "success"
        findings_count = 2 if mode == "fail" else 0

        # Registra metricas ainda dentro do span raiz para anexar o trace_id como Exemplar
        runs_counter.add(1, {"branch": "main", "status": status_label})
        duration_hist.record(elapsed, {"branch": "main"})
        findings_gauge.add(findings_count, {"gate": "sca", "severity": "critical"})
        if mode != "fail":
            deploy_counter.add(
                1,
                {
                    "env": "prod",
                    "result": "success",
                    "gate_executed": "false" if mode == "bypass" else "true",
                },
            )

        print(
            f"[pipeline-sim] run_id={run_id} mode={mode} status={status_label} "
            f"duration={elapsed}s trace_id={trace_id_hex}"
        )

    # Critico em jobs efemeros: forca o flush antes de o container encerrar
    meter_provider.shutdown()
    tracer_provider.shutdown()


if __name__ == "__main__":
    main()

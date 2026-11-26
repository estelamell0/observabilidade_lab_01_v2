#!/usr/bin/env python3
"""Headless, zero-browser validation suite for Lab 01 (Turma 1747)."""

import ast
import json
import re
import unittest
from pathlib import Path

LAB_DIR = Path(__file__).resolve().parent.parent


class TestLab01Structure(unittest.TestCase):
    def test_required_files_exist(self) -> None:
        expected = [
            "docker-compose.yml",
            "README.md",
            "config/otel-collector-config.yaml",
            "config/prometheus.yml",
            "config/alert.rules.yaml",
            "config/tempo.yaml",
            "grafana/provisioning/datasources/datasources.yaml",
            "grafana/provisioning/dashboards/dashboards.yaml",
            "grafana/dashboards/saude_esteira.json",
            "pipeline_sim/Dockerfile",
            "pipeline_sim/simulate_pipeline.py",
        ]
        for rel in expected:
            with self.subTest(file=rel):
                self.assertTrue((LAB_DIR / rel).is_file(), f"Missing {rel}")

    def test_docker_compose_services_and_ports(self) -> None:
        compose = (LAB_DIR / "docker-compose.yml").read_text(encoding="utf-8")
        for service in ("tempo:", "otel-collector:", "prometheus:", "grafana:", "pipeline-sim:"):
            self.assertIn(service, compose)
        for port in ("4317:4317", "4318:4318", "8889:8889", "9090:9090", "3000:3000"):
            self.assertIn(port, compose)
        self.assertIn("--enable-feature=exemplar-storage", compose)

    def test_collector_processor_order_and_scrubbing(self) -> None:
        cfg = (LAB_DIR / "config/otel-collector-config.yaml").read_text(encoding="utf-8")
        self.assertIn("enable_open_metrics: true", cfg)
        self.assertIn("key: ci.token", cfg)
        self.assertIn("action: delete", cfg)
        self.assertIn("key: user.email", cfg)
        self.assertIn("action: hash", cfg)
        self.assertIn("delta_to_cumulative:", cfg)
        # Ensure memory_limiter precedes attributes/scrub, which precedes batch
        for line in cfg.splitlines():
            if "processors: [" in line:
                m_idx = line.index("memory_limiter")
                s_idx = line.index("attributes/scrub")
                b_idx = line.index("batch")
                self.assertLess(m_idx, s_idx)
                self.assertLess(s_idx, b_idx)

    def test_prometheus_and_alert_rules(self) -> None:
        prom = (LAB_DIR / "config/prometheus.yml").read_text(encoding="utf-8")
        self.assertIn("otel-collector:8889", prom)
        self.assertIn("alert.rules.yaml", prom)

        alerts = (LAB_DIR / "config/alert.rules.yaml").read_text(encoding="utf-8")
        self.assertIn("AltaTaxaDeFalhaPipeline", alerts)
        self.assertIn("DeploySemCoberturaDeGate", alerts)
        self.assertIn("for: 0m", alerts)

    def test_grafana_provisioning_and_dashboard_json(self) -> None:
        ds = (LAB_DIR / "grafana/provisioning/datasources/datasources.yaml").read_text(encoding="utf-8")
        self.assertIn("exemplarTraceIdDestinations", ds)
        self.assertIn("datasourceUid: tempo", ds)

        dash_raw = (LAB_DIR / "grafana/dashboards/saude_esteira.json").read_text(encoding="utf-8")
        dash = json.loads(dash_raw)
        self.assertEqual(dash["uid"], "lab01-esteira")
        self.assertEqual(len(dash["panels"]), 4)

    def test_simulator_python_syntax_and_shutdown(self) -> None:
        src = (LAB_DIR / "pipeline_sim/simulate_pipeline.py").read_text(encoding="utf-8")
        ast.parse(src)
        self.assertIn("meter_provider.shutdown()", src)
        self.assertIn("tracer_provider.shutdown()", src)
        self.assertIn("pipeline-runner-01", src)
        self.assertIn("AggregationTemporality.DELTA", src)
        self.assertIn("ci.token", src)
        self.assertIn("user.email", src)

    def test_readme_editorial_constraints(self) -> None:
        readme = (LAB_DIR / "README.md").read_text(encoding="utf-8")
        forbidden = [
            r"CY-SE-014",
            r"Ada Tech",
            r"\bAda\b",
            r"\bleigo\b",
            r"sem conhecimento",
            r"nível fácil",
            r"Aula 0?[45]",
            r"próxima aula",
            r"\b(?:10|15|20|30|45|50|60) min\b",
            r"\b3h\b",
        ]
        for pattern in forbidden:
            with self.subTest(pattern=pattern):
                self.assertIsNone(re.search(pattern, readme, flags=re.IGNORECASE))


if __name__ == "__main__":
    unittest.main(verbosity=2)

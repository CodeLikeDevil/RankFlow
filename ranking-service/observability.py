import json
import logging
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Dict, Optional


class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra_fields = getattr(record, "extra_fields", None)
        if extra_fields:
            payload.update(extra_fields)
        return json.dumps(payload)


def configure_logging(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))
    logger.propagate = False
    return logger


class MetricsRegistry:
    def __init__(self):
        self._lock = threading.Lock()
        self._counters: Dict[str, Dict[str, object]] = {}
        self._histograms: Dict[str, Dict[str, object]] = {}

    def increment(self, name: str, labels: Optional[Dict[str, str]] = None, value: float = 1) -> None:
        key = self._metric_key(name, labels or {})
        with self._lock:
            metric = self._counters.setdefault(key, {"name": name, "labels": labels or {}, "value": 0.0})
            metric["value"] = float(metric["value"]) + value

    def observe(self, name: str, value: float, labels: Optional[Dict[str, str]] = None) -> None:
        key = self._metric_key(name, labels or {})
        buckets = [5, 10, 25, 50, 100, 250, 500, 1000, float("inf")]
        with self._lock:
            histogram = self._histograms.setdefault(
                key,
                {
                    "name": name,
                    "labels": labels or {},
                    "buckets": {bucket: 0 for bucket in buckets},
                },
            )
            for bucket in buckets:
                if value <= bucket:
                    histogram["buckets"][bucket] += 1

    def render_prometheus(self) -> str:
        lines = []
        with self._lock:
            for metric in self._counters.values():
                lines.append(f'{self._metric_key(metric["name"], metric["labels"])} {metric["value"]}')
            for histogram in self._histograms.values():
                for bucket, value in histogram["buckets"].items():
                    suffix = bucket if bucket != float("inf") else "+Inf"
                    labels = dict(histogram["labels"])
                    labels["le"] = str(suffix)
                    metric_name = f'{histogram["name"]}_bucket'
                    lines.append(f'{self._metric_key(metric_name, labels)} {value}')
        return "\n".join(lines)

    @staticmethod
    def _metric_key(name: str, labels: Dict[str, str]) -> str:
        if not labels:
            return name
        rendered = ",".join(f'{key}="{labels[key]}"' for key in sorted(labels))
        return f"{name}{{{rendered}}}"


metrics = MetricsRegistry()


class _MetricsHandler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.path != "/metrics":
            self.send_response(404)
            self.end_headers()
            return

        body = metrics.render_prometheus().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):  # noqa: A003
        return


def start_metrics_server(port: int) -> HTTPServer:
    server = HTTPServer(("0.0.0.0", port), _MetricsHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def time_call(metric_name: str, labels: Optional[Dict[str, str]] = None):
    start = time.perf_counter()

    def record() -> None:
        elapsed_ms = (time.perf_counter() - start) * 1000
        metrics.observe(metric_name, elapsed_ms, labels or {})

    return record

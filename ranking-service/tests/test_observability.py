import json
import logging

from observability import JsonFormatter, MetricsRegistry, time_call


def test_json_formatter_includes_extra_fields():
    formatter = JsonFormatter()
    record = logging.LogRecord("rankflow", logging.INFO, __file__, 10, "hello", (), None)
    record.extra_fields = {"event": "rank_request", "user_id": "u1"}

    rendered = formatter.format(record)
    payload = json.loads(rendered)

    assert payload["message"] == "hello"
    assert payload["event"] == "rank_request"
    assert payload["user_id"] == "u1"


def test_metrics_registry_renders_counters_and_histograms():
    registry = MetricsRegistry()
    registry.increment("requests_total", {"status": "ok"})
    registry.observe("request_duration_ms", 42, {"route": "/feed"})

    rendered = registry.render_prometheus()

    assert 'requests_total{status="ok"} 1.0' in rendered
    assert 'request_duration_ms_bucket{le="50",route="/feed"} 1' in rendered


def test_time_call_records_a_histogram_observation():
    registry = MetricsRegistry()
    callback = time_call("latency_ms", {"component": "rank"})

    from observability import metrics as global_metrics
    original_histograms = global_metrics._histograms
    try:
        global_metrics._histograms = registry._histograms
        callback()
    finally:
        global_metrics._histograms = original_histograms

    rendered = registry.render_prometheus()
    assert 'latency_ms_bucket{component="rank",le="+Inf"}' in rendered

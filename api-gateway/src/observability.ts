import { NextFunction, Request, Response } from 'express';
import { randomUUID } from 'crypto';
import { performance } from 'perf_hooks';

type Labels = Record<string, string | number>;

interface CounterMetric {
    name: string;
    labels: Labels;
    value: number;
}

interface HistogramBucket {
    le: number;
    count: number;
}

interface HistogramMetric {
    name: string;
    labels: Labels;
    buckets: HistogramBucket[];
}

class MetricsRegistry {
    private counters = new Map<string, CounterMetric>();
    private histograms = new Map<string, HistogramMetric>();

    increment(name: string, labels: Labels = {}, value = 1): void {
        const key = this.key(name, labels);
        const metric = this.counters.get(key);
        if (metric) {
            metric.value += value;
            return;
        }

        this.counters.set(key, { name, labels, value });
    }

    observe(name: string, value: number, labels: Labels = {}): void {
        const key = this.key(name, labels);
        const histogram = this.histograms.get(key) || {
            name,
            labels,
            buckets: [
                { le: 5, count: 0 },
                { le: 10, count: 0 },
                { le: 25, count: 0 },
                { le: 50, count: 0 },
                { le: 100, count: 0 },
                { le: 250, count: 0 },
                { le: 500, count: 0 },
                { le: 1000, count: 0 },
                { le: Number.POSITIVE_INFINITY, count: 0 }
            ]
        };

        for (const bucket of histogram.buckets) {
            if (value <= bucket.le) {
                bucket.count += 1;
            }
        }

        this.histograms.set(key, histogram);
    }

    renderPrometheus(): string {
        const lines: string[] = [];

        for (const metric of this.counters.values()) {
            lines.push(`${this.key(metric.name, metric.labels)} ${metric.value}`);
        }

        for (const histogram of this.histograms.values()) {
            for (const bucket of histogram.buckets) {
                const suffix = Number.isFinite(bucket.le) ? bucket.le : '+Inf';
                lines.push(`${this.key(`${histogram.name}_bucket`, { ...histogram.labels, le: suffix })} ${bucket.count}`);
            }
        }

        return lines.join('\n');
    }

    private key(name: string, labels: Labels): string {
        const entries = Object.entries(labels);
        if (entries.length === 0) {
            return name;
        }

        const rendered = entries
            .sort(([a], [b]) => a.localeCompare(b))
            .map(([k, v]) => `${k}="${String(v)}"`)
            .join(',');

        return `${name}{${rendered}}`;
    }
}

const metricsRegistry = new MetricsRegistry();

declare global {
    namespace Express {
        interface Request {
            requestId?: string;
            traceId?: string;
        }
    }
}

export function logEvent(event: string, payload: Record<string, unknown>): void {
    console.log(JSON.stringify({
        timestamp: new Date().toISOString(),
        level: 'info',
        event,
        ...payload
    }));
}

export function requestContextMiddleware(req: Request, res: Response, next: NextFunction): void {
    req.requestId = String(req.header('x-request-id') || randomUUID());
    req.traceId = String(req.header('x-trace-id') || req.requestId);

    res.setHeader('x-request-id', req.requestId);
    res.setHeader('x-trace-id', req.traceId);
    next();
}

export function loggingMiddleware(req: Request, res: Response, next: NextFunction): void {
    const startedAt = performance.now();

    res.on('finish', () => {
        const durationMs = Number((performance.now() - startedAt).toFixed(2));
        metricsRegistry.increment('http_requests_total', {
            method: req.method,
            route: req.route?.path || req.path,
            status: res.statusCode
        });
        metricsRegistry.observe('http_request_duration_ms', durationMs, {
            method: req.method,
            route: req.route?.path || req.path
        });

        logEvent('http_request', {
            request_id: req.requestId,
            trace_id: req.traceId,
            method: req.method,
            path: req.path,
            status_code: res.statusCode,
            duration_ms: durationMs
        });
    });

    next();
}

export function metricsHandler(_req: Request, res: Response): void {
    res.type('text/plain').send(metricsRegistry.renderPrometheus());
}

export function recordGrpcCall(durationMs: number, status: 'ok' | 'error' | 'fallback'): void {
    metricsRegistry.increment('grpc_rank_calls_total', { status });
    metricsRegistry.observe('grpc_rank_duration_ms', durationMs, { status });
}

export function recordGatewayCache(kind: 'feed_stale', result: 'hit' | 'miss' | 'write'): void {
    metricsRegistry.increment('gateway_cache_events_total', { kind, result });
}

export function recordGatewayError(kind: string): void {
    metricsRegistry.increment('gateway_errors_total', { kind });
}

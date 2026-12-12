"""Tiny demo service with metrics, JSON logs (with trace_id) and traces,
plus a /chaos endpoint to inject faults for SRE practice."""
import json, os, random, time, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

provider = TracerProvider(resource=Resource.create({"service.name": os.getenv("OTEL_SERVICE_NAME", "demo-api")}))
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
    endpoint=os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://alloy:4317"), insecure=True)))
trace.set_tracer_provider(provider)
tracer = trace.get_tracer("demo-api")

REQS = Counter("http_requests_total", "HTTP requests", ["route", "status"])
LAT = Histogram("http_request_duration_seconds", "Request latency", ["route"],
                buckets=(.01, .025, .05, .1, .25, .5, 1, 2.5, 5))

chaos = {"mode": "off"}  # off | errors | latency | both
lock = threading.Lock()


def log(level, msg, **kw):
    ctx = trace.get_current_span().get_span_context()
    rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "level": level, "msg": msg}
    if ctx.is_valid:
        rec["trace_id"] = format(ctx.trace_id, "032x")
    rec.update(kw)
    print(json.dumps(rec), flush=True)


def checkout():
    with tracer.start_as_current_span("db.query") as span:
        delay = random.uniform(0.01, 0.06)
        if chaos["mode"] in ("latency", "both"):
            delay += random.uniform(0.8, 2.0)
            span.set_attribute("db.slow", True)
        time.sleep(delay)
        if chaos["mode"] in ("errors", "both") and random.random() < 0.4:
            span.set_attribute("error", True)
            raise RuntimeError("db connection pool exhausted")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/metrics":
            return self._send(200, generate_latest(), CONTENT_TYPE_LATEST)
        if u.path == "/healthz":
            return self._send(200, {"ok": True})
        if u.path == "/chaos":
            mode = parse_qs(u.query).get("mode", [None])[0]
            if mode in ("off", "errors", "latency", "both"):
                with lock:
                    chaos["mode"] = mode
                log("warn", "chaos mode changed", mode=mode)
            return self._send(200, chaos)
        if u.path == "/checkout":
            start = time.time()
            with tracer.start_as_current_span("GET /checkout"):
                try:
                    checkout()
                    status = 200
                    log("info", "checkout ok")
                    self._send(200, {"order": "ok"})
                except Exception as e:
                    status = 500
                    log("error", "checkout failed", error=str(e))
                    self._send(500, {"error": str(e)})
            LAT.labels("/checkout").observe(time.time() - start)
            REQS.labels("/checkout", str(status)).inc()
            return
        self._send(404, {"error": "not found"})


if __name__ == "__main__":
    log("info", "demo-api starting", port=8000)
    ThreadingHTTPServer(("0.0.0.0", 8000), H).serve_forever()

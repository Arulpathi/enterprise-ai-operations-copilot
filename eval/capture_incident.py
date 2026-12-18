"""Generate non-confidential measured telemetry from a loopback-only fault-injection lab.

The test API uses an intentionally held semaphore as a simulated connection pool.
HTTP status codes and client-observed latencies are measured, not invented.
This is not a database benchmark or real outage.
"""

import csv
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from math import ceil
from pathlib import Path
from threading import BoundedSemaphore, Thread
import time
from urllib.error import HTTPError
from urllib.request import urlopen

from ops_copilot.custom import METRIC_COLUMNS


def capture(destination: Path):
    pool = BoundedSemaphore(1)
    logs = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            # Do not log client addresses, input URLs or headers.
            pass

        def do_GET(self):
            acquired = pool.acquire(blocking=False)
            if acquired:
                status = 200
                pool.release()
            else:
                status = 503
                logs.append(f"{datetime.now(timezone.utc).isoformat()} ERROR DB_POOL_EXHAUSTED")
            self.send_response(status)
            self.end_headers()
            self.wfile.write(b"test")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    rows = []
    try:
        for faults in (0, 4, 8):
            durations, errors = [], 0
            start_cpu, start_wall = time.process_time(), time.perf_counter()
            for idx in range(8):
                blocked = idx < faults
                if blocked:
                    pool.acquire()
                started = time.perf_counter()
                try:
                    with urlopen(f"http://127.0.0.1:{server.server_port}/checkout", timeout=3) as res:
                        errors += res.status >= 400
                        res.read()
                except HTTPError as exc:
                    errors += 1
                    exc.close()
                finally:
                    durations.append((time.perf_counter() - started) * 1000)
                    if blocked:
                        pool.release()
            wall = time.perf_counter() - start_wall
            cpu = min(100.0, max(0.0, (time.process_time() - start_cpu) / wall * 100))
            p95 = sorted(durations)[ceil(len(durations) * 0.95) - 1]
            rows.append(
                dict(
                    zip(
                        METRIC_COLUMNS,
                        (
                            datetime.now(timezone.utc).isoformat(),
                            errors / 8 * 100,
                            round(p95, 3),
                            round(cpu, 3),
                        ),
                    )
                )
            )
    finally:
        server.shutdown()
        server.server_close()
        worker.join()
    destination.mkdir(parents=True, exist_ok=True)
    with (destination / "metrics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, METRIC_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    (destination / "incident.log").write_text("\n".join(logs) + "\n", encoding="utf-8")
    return rows


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("local-capture"))
    args = parser.parse_args()
    print(capture(args.output))
    print(
        "Upload incident.log and metrics.csv, select Database pool saturated (the deliberately injected fault)."
    )
    print("CPU measures the combined local test process; timings vary. No external service is contacted.")

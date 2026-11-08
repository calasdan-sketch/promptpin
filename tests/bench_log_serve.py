"""Micro-benchmark for client.log_serve (not a test; not shipped).

Run: python tests/bench_log_serve.py [N]
Prints p50/p95 wall time per call on a fresh database in a temp directory.
"""

from __future__ import annotations

import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from promptpin.client import log_serve  # noqa: E402


def main(n: int = 2000) -> None:
    with tempfile.TemporaryDirectory() as d:
        db = Path(d) / "state.db"
        log_serve(db, prompt="warmup", sha="s")  # schema + WAL once
        times = []
        for i in range(n):
            start = time.perf_counter()
            log_serve(db, prompt="c", sha="abc123", model="m", request_id=str(i), latency_ms=1.0)
            times.append((time.perf_counter() - start) * 1000)
    q = statistics.quantiles(times, n=100)
    print(f"log_serve x{n}: p50 {q[49]:.3f} ms, p95 {q[94]:.3f} ms")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 2000)

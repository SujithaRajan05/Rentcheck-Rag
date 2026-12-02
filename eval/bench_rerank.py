"""Benchmark reranker speed & peak RAM for RERANK_TOP_N = 5, 10, 20 and model loading modes."""

from __future__ import annotations

import argparse
import ctypes
import json
import subprocess
import sys
import time
from ctypes import wintypes

from app.ingest.build_index import PROJECT_ROOT, get_free_ram_gb


class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def get_peak_ram_mb() -> float:
    """Return PeakWorkingSetSize of the current process in MB (Windows)."""
    psapi = ctypes.WinDLL("psapi")
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
        wintypes.DWORD,
    ]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    counters = PROCESS_MEMORY_COUNTERS()
    counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
    handle = kernel32.GetCurrentProcess()
    if not psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.cb):
        raise ctypes.WinError()
    return counters.PeakWorkingSetSize / (1024**2)


BENCH_QUERIES = [
    "security deposit refund",
    "can the landlord enter my house",
    "section 4-A registration",
    "rent increase",
]


def _run_rerank_worker(top_n: int) -> None:
    from app.retrieval.hybrid import release_embedder, search
    from app.retrieval.rerank import _get_reranker, release_reranker, rerank

    candidates_by_q = {}
    for q in BENCH_QUERIES:
        candidates_by_q[q] = search(q, top_k=top_n)
    release_embedder()

    # Warm-load reranker once before timing per-query latency
    _get_reranker()
    t0 = time.perf_counter()
    for q in BENCH_QUERIES:
        rerank(q, candidates_by_q[q], top_k=5)
    elapsed = time.perf_counter() - t0
    peak_mb = get_peak_ram_mb()
    release_reranker()

    print(
        json.dumps(
            {
                "top_n": top_n,
                "queries": len(BENCH_QUERIES),
                "total_s": round(elapsed, 3),
                "sec_per_query": round(elapsed / len(BENCH_QUERIES), 3),
                "peak_ram_mb": round(peak_mb, 1),
            }
        )
    )


def _run_ram_worker(mode: str) -> None:
    from app.retrieval.hybrid import _get_embedder, release_embedder, search
    from app.retrieval.rerank import _get_reranker, release_reranker, rerank

    if mode == "sequential":
        _get_embedder("intfloat/multilingual-e5-base")
        cands = search(BENCH_QUERIES[0], top_k=20)
        release_embedder()
        _get_reranker()
        rerank(BENCH_QUERIES[0], cands, top_k=5)
        peak_mb = get_peak_ram_mb()
        release_reranker()
    elif mode == "together":
        _get_embedder("intfloat/multilingual-e5-base")
        _get_reranker()
        cands = search(BENCH_QUERIES[0], top_k=20)
        rerank(BENCH_QUERIES[0], cands, top_k=5)
        peak_mb = get_peak_ram_mb()
        release_embedder()
        release_reranker()
    else:
        raise ValueError(f"Unknown mode: {mode}")

    print(json.dumps({"mode": mode, "peak_ram_mb": round(peak_mb, 1)}))


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark reranker speed and peak RAM.")
    parser.add_argument("--worker-top-n", type=int, default=None)
    parser.add_argument("--worker-ram-mode", choices=["sequential", "together"], default=None)
    args = parser.parse_args()

    if args.worker_top_n is not None:
        _run_rerank_worker(args.worker_top_n)
        return
    if args.worker_ram_mode is not None:
        _run_ram_worker(args.worker_ram_mode)
        return

    print(f"Free RAM before benchmarks: {get_free_ram_gb():.2f} GB")
    print("\n=== Rerank Speed & Peak RAM by RERANK_TOP_N ===")
    print("| RERANK_TOP_N | Queries | Total (s) | Sec / Query | Peak RAM (MB) |")
    print("|---:|---:|---:|---:|---:|")
    for n in (5, 10, 20):
        proc = subprocess.run(
            [sys.executable, "-m", "eval.bench_rerank", "--worker-top-n", str(n)],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(proc.stdout.strip().splitlines()[-1])
        print(
            f"| {data['top_n']} | {data['queries']} | {data['total_s']:.3f} | "
            f"{data['sec_per_query']:.3f} | {data['peak_ram_mb']:.1f} |"
        )

    print("\n=== Peak RAM: One-at-a-time vs Both Models Together ===")
    for mode in ("sequential", "together"):
        proc = subprocess.run(
            [sys.executable, "-m", "eval.bench_rerank", "--worker-ram-mode", mode],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(proc.stdout.strip().splitlines()[-1])
        print(f"- {data['mode']}: peak_ram = {data['peak_ram_mb']:.1f} MB ({data['peak_ram_mb']/1024:.2f} GB)")


if __name__ == "__main__":
    main()

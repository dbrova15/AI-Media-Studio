"""Вимірювання локального синтезу без музичного чи відеомонтажу."""

import csv
from pathlib import Path
import time

from tools.resource_monitor import ResourceMonitor
from ..runtime import read_json, write_json
from .engines import ACE, STABLE, engine_for
from .synthesis import synthesize


def benchmark(request, output, server_pid=None):
    if server_pid is not None and "engine" not in request and "model" not in request:
        request = {**request, "engine": ACE}
    engine = engine_for(request)
    if engine != STABLE and server_pid is None:
        raise ValueError("Бенчмарк ACE-Step потребує --server-pid.")
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    if engine == STABLE:
        result = synthesize(request, output / "synthesis")
        resources = read_json(Path(result["attempt"]) / "resources.json")
        samples, peaks, errors = resources["samples"], resources["peaks"], resources["errors"]
    else:
        monitor = ResourceMonitor(server_pid)
        with monitor:
            result = synthesize(request, output / "synthesis")
        samples, peaks, errors = monitor.samples, monitor.peaks(), sorted(monitor.errors)
    report = {**result, "wall_seconds": round(time.monotonic() - started, 3),
              "baseline": samples[0], "peaks": peaks, "resource_errors": errors}
    with (output / "resources.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("seconds", "gpu_vram_mib", "comfy_ram_mib", "system_ram_mib"))
        writer.writeheader()
        writer.writerows(samples)
    write_json(output / "result.json", report)
    return report

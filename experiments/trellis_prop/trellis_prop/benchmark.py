"""Compare a completed TRELLIS job with measurements of the same Blender-only task."""

from __future__ import annotations

import math
from pathlib import Path

from .jobs import read_json
from .settings import InputError


def compare(job_report: Path, baseline_report: Path, trellis_opencode_calls: int | None = None) -> dict:
    job = read_json(job_report)
    baseline = read_json(baseline_report)
    if job["status"] != "COMPLETED" or baseline.get("technical_passed") is not True:
        raise InputError("Both runs need completed technical verification")
    if baseline.get("reference_sha256") != job["source"]["normalized"]["sha256"]:
        raise InputError("Use the same normalized reference image for both runs")
    request = job["request"]
    constraints = {key: request[key] for key in ("prompt", "height_m", "pivot", "triangle_budget", "reviewer_model")}
    if baseline.get("constraints") != constraints:
        raise InputError("The benchmark requires the same design and delivery constraints")
    duration = baseline.get("wall_sec")
    calls = baseline.get("opencode_calls")
    if (type(duration) not in (float, int) or not math.isfinite(duration) or duration <= 0
            or type(calls) is not int or calls < 0):
        raise InputError("The Blender baseline needs a wall time and OpenCode call count")
    elapsed = job["timings_sec"]["wall"]
    return {
        "design": constraints, "reference_sha256": baseline["reference_sha256"],
        "blender_only": {"wall_sec": duration, "opencode_calls": calls},
        "trellis": {"wall_sec": elapsed, "opencode_calls": trellis_opencode_calls,
                    "timings_sec": job["timings_sec"], "worker_model_calls": job["calls"],
                    "visual_review": job["review"]["verdict"]},
        "wall_sec_saved": round(duration - elapsed, 3),
    }

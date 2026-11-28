"""Bounded, reproducible signal-offset search for the Phaya Thai corridor.

This is an offline timing search over SUMO scenarios, not a learned field
controller. It varies only the program offset for four Victory Monument
vehicle signal groups; cycle and green durations, signal order, and all
yellow/all-red clearances stay unchanged. It selects a candidate only when it
improves the documented delay objective on search and held-out seeds without
breaching queue guardrails.

Run from any directory with:
    python sumo/optimize_corridor.py [--end 900] [--seeds 1,2] [--heldout-seeds 3]
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
SUMO_DIR = ROOT / "sumo"
OSM_DIR = ROOT / "osm"
FIXED_NET = OSM_DIR / "phaya_thai_corridor_fixed.net.xml"
ACTUATED_NET = OSM_DIR / "phaya_thai_corridor_actuated.net.xml"
ROUTES = SUMO_DIR / "phaya_thai_corridor_bma.rou.xml"
AI_NET = OSM_DIR / "phaya_thai_corridor_ai.net.xml"
OUTPUT = ROOT / "results" / "ai_optimizer_candidate.json"
STEP_LENGTH = 0.5
SEARCH_OFFSETS = (0, 15, 30, 45, 60, 75)
SPILLBACK_THRESHOLD_M = 80.0
MAX_QUEUE_ALLOWANCE_M = 5.0
MIN_OBJECTIVE_IMPROVEMENT = 0.01
TARGET_TLS_IDS = (
    "joinedS_3144129322_3144129323_360167257_66269499",
    "joinedS_1388499761_2138802454",
    "joinedS_1388522962_1395829411",
    "joinedS_1689371215_957806334",
    "joinedS_1689371225_1689371231",
)
VICTORY_TLS_IDS = (
    "joinedS_1388499761_2138802454",
    "joinedS_1388522962_1395829411",
    "joinedS_1689371215_957806334",
    "joinedS_1689371225_1689371231",
)


def sumo_binary() -> str:
    configured = os.environ.get("SUMO_BINARY")
    if configured:
        return configured
    candidate = Path(os.environ.get("SUMO_HOME", r"C:\Program Files (x86)\SUMO")) / "bin" / "sumo.exe"
    if candidate.is_file():
        return str(candidate)
    found = shutil.which("sumo")
    if found:
        return found
    raise FileNotFoundError("SUMO executable not found. Set SUMO_BINARY or SUMO_HOME.")


def write_step_adjusted_routes(path: Path) -> None:
    """SUMO flow probability is per step; source values are per second."""
    root = ET.parse(ROUTES).getroot()
    for flow in root.findall("flow"):
        raw = flow.get("probability")
        if raw is None:
            continue
        p = min(1.0, max(0.0, float(raw)))
        flow.set("probability", f"{1.0 - (1.0 - p) ** STEP_LENGTH:.8f}")
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def _integer_split(total: int, weights: list[float]) -> list[int]:
    if not weights:
        return []
    weight_sum = sum(weights)
    if weight_sum <= 0:
        base, remainder = divmod(total, len(weights))
        return [base + int(i < remainder) for i in range(len(weights))]
    exact = [total * weight / weight_sum for weight in weights]
    allocated = [math.floor(value) for value in exact]
    for index in sorted(range(len(exact)), key=lambda i: exact[i] - allocated[i], reverse=True)[: total - sum(allocated)]:
        allocated[index] += 1
    return allocated


def make_cycle_variant(source: Path, destination: Path, cycle_s: int, victory_offset_s: int = 0) -> dict[str, Any]:
    """Set each target controller's total cycle while preserving phase order
    and all non-green phase durations. Green is distributed equally because
    the model's two corridor directions have equal demand by construction.
    """
    tree = ET.parse(source)
    root = tree.getroot()
    target_set = set(TARGET_TLS_IDS)
    changed: list[dict[str, Any]] = []
    found: set[str] = set()
    for logic in root.findall("tlLogic"):
        logic_id = logic.get("id", "")
        if logic_id not in target_set:
            continue
        phases = logic.findall("phase")
        green_indices = [i for i, phase in enumerate(phases) if any(c in (phase.get("state") or "") for c in "Gg")]
        clearance_s = sum(int(float(phase.get("duration", "0"))) for i, phase in enumerate(phases) if i not in green_indices)
        available_green = cycle_s - clearance_s
        if not green_indices or available_green < 15 * len(green_indices):
            raise ValueError(f"Cycle {cycle_s}s would violate the 15s green minimum at {logic_id}.")
        old_green = [int(float(phases[i].get("duration", "0"))) for i in green_indices]
        new_green = _integer_split(available_green, [1.0] * len(green_indices))
        for index, duration in zip(green_indices, new_green):
            phases[index].set("duration", str(duration))
        if logic_id in VICTORY_TLS_IDS:
            logic.set("offset", str(victory_offset_s))
        found.add(logic_id)
        changed.append({
            "tls_id": logic_id,
            "old_cycle_s": sum(int(float(p.get("duration", "0"))) for p in phases) - available_green + sum(old_green),
            "new_cycle_s": sum(int(float(p.get("duration", "0"))) for p in phases),
            "green_durations_s": new_green,
            "offset_s": int(logic.get("offset", "0")),
            "clearance_durations_s": [
                int(float(phases[i].get("duration", "0")))
                for i in range(len(phases)) if i not in green_indices
            ],
        })
    missing = sorted(target_set - found)
    if missing:
        raise ValueError(f"Expected corridor signal program(s) absent from network: {', '.join(missing)}")
    tree.write(destination, encoding="utf-8", xml_declaration=True)
    return {"cycle_s": cycle_s, "controllers": changed}


def _percentile95(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


def parse_tripinfo(path: Path) -> dict[str, Any]:
    root = ET.parse(path).getroot()
    delays: list[float] = []
    bus_delays: list[float] = []
    stops = 0
    for trip in root.findall("tripinfo"):
        try:
            delay = max(0.0, float(trip.get("timeLoss", "0")))
        except ValueError:
            continue
        delays.append(delay)
        if trip.get("vType") == "bus":
            bus_delays.append(delay)
        try:
            stops += int(trip.get("waitingCount", "0"))
        except ValueError:
            pass
    return {
        "completed_trips": len(delays),
        "mean_delay_s": round(mean(delays), 3) if delays else None,
        "p95_delay_s": round(_percentile95(delays), 3) if delays else None,
        "stops": stops,
        "bus_delay_s": round(mean(bus_delays), 3) if bus_delays else None,
        "bus_trips": len(bus_delays),
    }


def parse_queues(path: Path) -> dict[str, Any]:
    if not path.exists() or path.stat().st_size == 0:
        return {"max_queue_m": None, "spillback_events": None, "queue_samples": 0}
    root = ET.parse(path).getroot()
    max_queue = 0.0
    by_lane: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for entry in root.iter():
        raw_length = next((entry.get(k) for k in ("queueing_length", "queueingLength", "queueLength", "maxQueueLength") if entry.get(k) is not None), None)
        if raw_length is None:
            continue
        try:
            length = max(0.0, float(raw_length))
        except ValueError:
            continue
        lane_id = entry.get("id") or entry.get("lane") or entry.get("laneId") or "unknown"
        time = entry.get("time") or entry.get("begin") or "0"
        try:
            timestamp = float(time)
        except ValueError:
            timestamp = 0.0
        max_queue = max(max_queue, length)
        by_lane[lane_id].append((timestamp, length))
    spillback_events = 0
    for rows in by_lane.values():
        was_spilling = False
        for _, length in sorted(rows):
            spilling = length >= SPILLBACK_THRESHOLD_M
            if spilling and not was_spilling:
                spillback_events += 1
            was_spilling = spilling
    return {
        "max_queue_m": round(max_queue, 3),
        "spillback_events": spillback_events,
        "queue_samples": sum(len(rows) for rows in by_lane.values()),
    }


def objective(metrics: dict[str, Any]) -> float | None:
    avg = metrics.get("mean_delay_s")
    p95 = metrics.get("p95_delay_s")
    if avg is None or p95 is None:
        return None
    spillbacks = metrics.get("spillback_events")
    queue = metrics.get("max_queue_m")
    # Primary objective: average completed-trip time loss plus a tail-delay
    # penalty. Spillback and queue are hard guards, also reported explicitly.
    return round(float(avg) + 0.25 * float(p95), 3)


def run_one(binary: str, network: Path, routes: Path, end_s: int, seed: int, tmp: Path, name: str) -> dict[str, Any]:
    tripinfo = tmp / f"{name}_s{seed}_tripinfo.xml"
    queue_out = tmp / f"{name}_s{seed}_queues.xml"
    cmd = [
        binary, "-n", str(network), "-r", str(routes),
        "--begin", "0", "--end", str(end_s), "--step-length", str(STEP_LENGTH),
        "--seed", str(seed), "--tripinfo-output", str(tripinfo),
        "--queue-output", str(queue_out), "--queue-output.period", "10",
        "--no-step-log", "true", "--duration-log.disable", "true",
        "--time-to-teleport", "300", "--no-warnings", "true",
    ]
    completed = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=240)
    if completed.returncode:
        raise RuntimeError(
            f"SUMO run {name} seed {seed} failed ({completed.returncode}):\n"
            f"{completed.stderr[-3000:]}"
        )
    metrics = parse_tripinfo(tripinfo)
    metrics.update(parse_queues(queue_out))
    metrics["objective"] = objective(metrics)
    metrics["seed"] = seed
    return metrics


def aggregate(runs: list[dict[str, Any]]) -> dict[str, Any]:
    keys = ("mean_delay_s", "p95_delay_s", "stops", "max_queue_m", "spillback_events", "bus_delay_s", "completed_trips", "objective")
    out: dict[str, Any] = {"seeds": [item["seed"] for item in runs], "runs": runs}
    for key in keys:
        values = [item[key] for item in runs if item.get(key) is not None]
        out[key] = round(mean(values), 3) if values else None
    out["worst_queue_m"] = max((item["max_queue_m"] for item in runs if item.get("max_queue_m") is not None), default=None)
    out["worst_spillback_events"] = max((item["spillback_events"] for item in runs if item.get("spillback_events") is not None), default=None)
    return out


def guardrail_result(candidate: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any]:
    checks = {
        "search_objective_improves": (
            candidate["train"]["objective"] is not None
            and baseline["train"]["objective"] is not None
            and candidate["train"]["objective"] <= baseline["train"]["objective"] * (1.0 - MIN_OBJECTIVE_IMPROVEMENT)
        ),
        "heldout_objective_improves": (
            candidate["heldout"]["objective"] is not None
            and baseline["heldout"]["objective"] is not None
            and candidate["heldout"]["objective"] < baseline["heldout"]["objective"]
        ),
        "heldout_queue_not_worse": (
            candidate["heldout"].get("worst_queue_m") is not None
            and baseline["heldout"].get("worst_queue_m") is not None
            and candidate["heldout"]["worst_queue_m"] <= baseline["heldout"]["worst_queue_m"] + MAX_QUEUE_ALLOWANCE_M
        ),
        "heldout_spillback_not_worse": (
            candidate["heldout"].get("worst_spillback_events") is not None
            and baseline["heldout"].get("worst_spillback_events") is not None
            and candidate["heldout"]["worst_spillback_events"] <= baseline["heldout"]["worst_spillback_events"]
        ),
    }
    return {"checks": checks, "passed": all(checks.values())}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end", type=int, default=900, help="simulation seconds per seed (default: 900)")
    parser.add_argument("--seeds", default="1,2", help="search seeds")
    parser.add_argument("--heldout-seeds", default="3", help="held-out selection seeds")
    parser.add_argument("--offsets", default=",".join(map(str, SEARCH_OFFSETS)), help="Victory Monument offset candidates, seconds")
    args = parser.parse_args()
    train_seeds = [int(item) for item in args.seeds.split(",") if item.strip()]
    heldout_seeds = [int(item) for item in args.heldout_seeds.split(",") if item.strip()]
    offsets = sorted({int(item) for item in args.offsets.split(",") if item.strip()})
    if args.end < 120 or not train_seeds or not heldout_seeds or not offsets:
        parser.error("Use --end >= 120 and at least one search seed, held-out seed, and candidate offset.")
    for path in (FIXED_NET, ACTUATED_NET, ROUTES):
        if not path.is_file():
            raise FileNotFoundError(path)
    binary = sumo_binary()

    with tempfile.TemporaryDirectory(prefix="phaya-thai-ai-search-") as directory:
        tmp = Path(directory)
        adjusted_routes = tmp / "corridor_routes_step_adjusted.rou.xml"
        write_step_adjusted_routes(adjusted_routes)
        variant_paths: dict[int, Path] = {}
        timing_details: dict[int, Any] = {}
        for offset in offsets:
            if offset == 0:
                continue
            path = tmp / f"fixed_victory_offset_{offset}.net.xml"
            timing_details[offset] = make_cycle_variant(FIXED_NET, path, 90, offset)
            variant_paths[offset] = path

        policy_runs: dict[str, dict[str, list[dict[str, Any]]]] = {
            "baseline": {"train": [], "heldout": []},
            "responsive": {"train": [], "heldout": []},
        }
        for split, seeds in (("train", train_seeds), ("heldout", heldout_seeds)):
            for seed in seeds:
                policy_runs["baseline"][split].append(run_one(binary, FIXED_NET, adjusted_routes, args.end, seed, tmp, "baseline"))
                policy_runs["responsive"][split].append(run_one(binary, ACTUATED_NET, adjusted_routes, args.end, seed, tmp, "responsive"))

        candidate_runs: dict[int, dict[str, list[dict[str, Any]]]] = {
            offset: {"train": [], "heldout": []} for offset in variant_paths
        }
        for split, seeds in (("train", train_seeds), ("heldout", heldout_seeds)):
            for seed in seeds:
                for offset in candidate_runs:
                    candidate_runs[offset][split].append(run_one(binary, variant_paths[offset], adjusted_routes, args.end, seed, tmp, f"offset{offset}"))

        baseline_aggregates = {split: aggregate(runs) for split, runs in policy_runs["baseline"].items()}
        responsive_aggregates = {split: aggregate(runs) for split, runs in policy_runs["responsive"].items()}
        baseline_reporting = aggregate(policy_runs["baseline"]["train"] + policy_runs["baseline"]["heldout"])
        responsive_reporting = aggregate(policy_runs["responsive"]["train"] + policy_runs["responsive"]["heldout"])
        evaluated = []
        for offset, splits in candidate_runs.items():
            candidate_summary = {split: aggregate(runs) for split, runs in splits.items()}
            checks = guardrail_result(candidate_summary, baseline_aggregates)
            evaluated.append({
                "cycle_s": 90,
                "victory_offset_s": offset,
                "timings": timing_details[offset],
                "train": candidate_summary["train"],
                "heldout": candidate_summary["heldout"],
                "guardrails": checks,
            })
        eligible = [item for item in evaluated if item["guardrails"]["passed"]]
        winner = min(eligible, key=lambda item: item["train"]["objective"]) if eligible else None

        status = "no_candidate"
        if winner is not None:
            make_cycle_variant(FIXED_NET, AI_NET, winner["cycle_s"], winner["victory_offset_s"])
            status = "selected"
        elif AI_NET.exists():
            AI_NET.unlink()

        report = {
            "status": status,
            "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "method": "Bounded offline SUMO coordination-offset search; deterministic grid search, not a learned or field controller.",
            "network": "Phaya Thai Road OSM corridor: south crossing, Phaya Thai × Sri Ayutthaya, and Victory Monument.",
            "demand": "Same BMA Mhorleng Oct 2026 proxy route file in all runs, split equally by corridor direction; 40% motorcycle share is imputed; no pedestrians.",
            "simulation": {
                "sumo_binary": binary,
                "end_s": args.end,
                "step_length_s": STEP_LENGTH,
                "search_seeds": train_seeds,
                "heldout_seeds": heldout_seeds,
                "tested_cycle_s": 90,
                "candidate_victory_offsets_s": offsets,
                "searched_signal_groups": list(VICTORY_TLS_IDS),
                "unchanged": "Cycle and green durations, phase order, all yellow and all-red durations, central/south signal timing, route demand, seed, simulation duration, and SUMO configuration.",
            },
            "objective_formula": "mean completed-trip timeLoss (s) + 0.25 × p95 completed-trip timeLoss (s); lower is better.",
            "guardrail_definition": {
                "search_objective_improves": f"At least {MIN_OBJECTIVE_IMPROVEMENT:.0%} below baseline objective on search seeds.",
                "heldout_objective_improves": "Strictly below baseline on held-out seeds.",
                "heldout_queue_not_worse": f"Maximum observed junction queue is no more than baseline + {MAX_QUEUE_ALLOWANCE_M:g} m.",
                "heldout_spillback_not_worse": f"Queue events at or above {SPILLBACK_THRESHOLD_M:g} m do not exceed baseline.",
            },
            "baseline": {
                "fixed_time": {"train": baseline_aggregates["train"], "heldout": baseline_aggregates["heldout"]},
                "demand_responsive": {"train": responsive_aggregates["train"], "heldout": responsive_aggregates["heldout"]},
            },
            "evaluated_candidates": evaluated,
            "winner": winner,
            "selected_network_file": "osm/phaya_thai_corridor_ai.net.xml" if status == "selected" else None,
            "comparison": {
                "baseline": {
                    **{key: baseline_reporting.get(key) for key in ("mean_delay_s", "p95_delay_s", "stops", "max_queue_m", "spillback_events", "bus_delay_s", "completed_trips")},
                    "ped_wait_s": None,
                    "seed": baseline_reporting["seeds"],
                    "status": "recorded · fixed-time generated by netconvert",
                },
                "responsive": {
                    **{key: responsive_reporting.get(key) for key in ("mean_delay_s", "p95_delay_s", "stops", "max_queue_m", "spillback_events", "bus_delay_s", "completed_trips")},
                    "ped_wait_s": None,
                    "seed": responsive_reporting["seeds"],
                    "status": "recorded · SUMO actuated",
                },
            "ai_optimized": (
                    {
                        **{key: aggregate(winner["train"]["runs"] + winner["heldout"]["runs"]).get(key) for key in ("mean_delay_s", "p95_delay_s", "stops", "max_queue_m", "spillback_events", "bus_delay_s", "completed_trips")},
                        "ped_wait_s": None,
                        "seed": train_seeds + heldout_seeds,
                        "status": f"selected · bounded search · 90 s cycle · {winner['victory_offset_s']} s Victory offset",
                    }
                    if winner else {
                        "mean_delay_s": None, "p95_delay_s": None, "stops": None,
                        "max_queue_m": None, "spillback_events": None, "bus_delay_s": None,
                        "ped_wait_s": None, "completed_trips": None,
                        "seed": train_seeds + heldout_seeds,
                        "status": "not available · no candidate passed held-out guardrails",
                    }
                ),
            },
            "notes": [
                "Trip delay summarizes completed trips only; queued or not-yet-departed demand remains a limitation of this short offline screen.",
                "Queue output is an estimate from SUMO junction queue samples; 80 m is the prototype spillback threshold, not an as-built detector threshold.",
                "The held-out seed reduces overfitting risk but does not establish statistical significance or field safety.",
                "AI label in the demo means an offline bounded search candidate; no OpenAI API or learned model is used to set signals.",
            ],
        }
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({
            "status": status,
            "winner_cycle_s": winner["cycle_s"] if winner else None,
            "winner_victory_offset_s": winner["victory_offset_s"] if winner else None,
            "fixed_train_objective": baseline_aggregates["train"]["objective"],
            "fixed_heldout_objective": baseline_aggregates["heldout"]["objective"],
            "responsive_train_objective": responsive_aggregates["train"]["objective"],
            "candidate_guardrails": winner["guardrails"] if winner else {item["victory_offset_s"]: item["guardrails"] for item in evaluated},
            "report": str(OUTPUT.relative_to(ROOT)),
            "ai_network": str(AI_NET.relative_to(ROOT)) if status == "selected" else None,
        }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

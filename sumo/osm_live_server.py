"""Local OSM SUMO/TraCI bridge for the Phaya Thai control-room viewer.

Run ``sumo\\run_osm_live_server.bat`` or launch this file with Python 3.14.
The bridge serves the project viewer on port 8765 and advances SUMO through a
single owner thread. It is a local, simulation-only model, not a live detector
feed or a field signal controller.
"""
from __future__ import annotations

import argparse
import json
import math
import mimetypes
import os
import queue
import shutil
import socket
import sys
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit


SUMO_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SUMO_DIR.parent
VIEWER_DIR = PROJECT_DIR / "viewer"
SUMO_HOME = Path(os.environ.get("SUMO_HOME", r"C:\Program Files (x86)\SUMO"))
SUMO_TOOLS = SUMO_HOME / "tools"
if SUMO_TOOLS.is_dir() and str(SUMO_TOOLS) not in sys.path:
    sys.path.insert(0, str(SUMO_TOOLS))

DEFAULT_FIXED_NETWORK = PROJECT_DIR / "osm" / "phaya_thai_corridor_fixed.net.xml"
DEFAULT_ACTUATED_NETWORK = PROJECT_DIR / "osm" / "phaya_thai_corridor_actuated.net.xml"
DEFAULT_AI_NETWORK = PROJECT_DIR / "osm" / "phaya_thai_corridor_ai.net.xml"
AI_REPORT_FILE = PROJECT_DIR / "results" / "ai_optimizer_candidate.json"
DEFAULT_ROUTES = SUMO_DIR / "phaya_thai_corridor_bma.rou.xml"
STEP_LENGTH = 0.5
EXTEND_ROUTE_METRES = 0.0
DEFAULT_PORT = 8765
MAX_BODY_BYTES = 16_384
PHONE_VEHICLE_PREFIX = "phone_moto"
SIMULATION_END = 7200

CORRIDOR_SIGNAL_GROUPS = [
    {
        "name": "South crossing · Phaya Thai / Phetchaburi",
        "ids": ("1714885722", "1714885724", "1714885726", "1714885727", "1714885732", "1714885736", "1714885738"),
    },
    {
        "name": "Phaya Thai Road × Sri Ayutthaya Road",
        "ids": ("joinedS_3144129322_3144129323_360167257_66269499", "66269499", "360167257", "3144129322", "3144129323"),
    },
    {
        "name": "Victory Monument",
        "ids": (
            "joinedS_1388499761_2138802454", "joinedS_1388522962_1395829411",
            "joinedS_1689371215_957806334", "joinedS_1689371225_1689371231",
            "2327064771", "957806334", "1388499761", "1388522962", "1395829411",
            "1689371215", "1689371225", "1689371231", "2138802454",
        ),
    },
]

try:
    import traci  # type: ignore[import-not-found]
except Exception as exc:  # Keep the HTTP server available for setup diagnostics.
    traci = None  # type: ignore[assignment]
    TRACI_IMPORT_ERROR = f"TraCI import failed: {exc}"
else:
    TRACI_IMPORT_ERROR = ""


SCENARIOS: dict[str, dict[str, str]] = {
    "baseline": {
        "label": "SUMO-generated fixed-time signals",
        "network_env": "fixed",
        "controller": "static",
    },
    "responsive": {
        "label": "SUMO-generated actuated signals",
        "network_env": "actuated",
        "controller": "actuated",
    },
    "ai_optimized": {
        "label": "Bounded simulation-search timing candidate",
        "network_env": "ai",
        "controller": "static",
    },
}
PROPOSAL_REASON = (
    "The OSM network has no separate pedestrian walk/clearance phase or "
    "motorcycle-only signal group. This proposal cannot be tested faithfully "
    "until those lane-level signal groups and pedestrian demand are modeled."
)


def _env_path(name: str, default: Path) -> Path:
    value = os.environ.get(name)
    if not value:
        return default.resolve()
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        candidate = PROJECT_DIR / candidate
    return candidate.resolve()


def _load_ai_report() -> dict[str, Any]:
    try:
        value = json.loads(AI_REPORT_FILE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _sumo_binary() -> str:
    configured = os.environ.get("SUMO_BINARY")
    if configured:
        return configured
    filename = "sumo-gui.exe" if os.environ.get("SUMO_GUI", "0").lower() in ("1", "true", "yes") else "sumo.exe"
    candidate = SUMO_HOME / "bin" / filename
    if candidate.is_file():
        return str(candidate)
    return shutil.which("sumo-gui" if filename.startswith("sumo-gui") else "sumo") or str(candidate)


def _path_distance(root: ET.Element, edge_id: str) -> float:
    edge = next((item for item in root.findall("edge") if item.get("id") == edge_id), None)
    if edge is None:
        return 0.0
    lanes = edge.findall("lane")
    if not lanes:
        return 0.0
    try:
        return max(float(lane.get("length", "0")) for lane in lanes)
    except ValueError:
        return 0.0


def _shortest_extension(
    start_edges: list[str],
    graph: dict[str, set[str]],
    lengths: dict[str, float],
    minimum_m: float,
    excluded: set[str],
    reverse: bool = False,
) -> list[str] | None:
    """Find the shortest connected edge path reaching ``minimum_m`` metres."""
    import heapq

    frontier: list[tuple[float, str, tuple[str, ...]]] = []
    best: dict[str, float] = {}
    for edge_id in start_edges:
        if edge_id in excluded:
            continue
        initial_distance = max(0.01, lengths.get(edge_id, 0.0))
        heapq.heappush(frontier, (initial_distance, edge_id, (edge_id,)))

    while frontier:
        distance, edge_id, path = heapq.heappop(frontier)
        if distance >= minimum_m:
            return list(reversed(path)) if reverse else list(path)
        if distance > best.get(edge_id, math.inf):
            continue
        best[edge_id] = distance
        for adjacent in graph.get(edge_id, set()):
            if adjacent in excluded or adjacent in path or adjacent == edge_id:
                continue
            next_distance = distance + max(0.01, lengths.get(adjacent, 0.0))
            if next_distance < best.get(adjacent, math.inf):
                heapq.heappush(frontier, (next_distance, adjacent, path + (adjacent,)))
    return None


def _route_graph(net_root: ET.Element) -> tuple[dict[str, set[str]], dict[str, set[str]], dict[str, float]]:
    # Every BMA template is shared by passenger cars, motorcycles, buses,
    # trucks, and three-wheelers. Only extend over edges with at least one lane
    # permitted for every modeled class; OSM service roads can be pedestrian-
    # only and would otherwise make SUMO reject flow departures.
    demand_classes = {"passenger", "motorcycle", "bus", "truck"}
    lengths: dict[str, float] = {}
    for edge in net_root.findall("edge"):
        edge_id = edge.get("id", "")
        if not edge_id or edge_id.startswith(":") or edge.get("function") == "internal":
            continue
        lanes = edge.findall("lane")
        usable = False
        for lane in lanes:
            allow = set((lane.get("allow") or "").split())
            disallow = set((lane.get("disallow") or "").split())
            if (not allow or demand_classes <= allow) and not demand_classes.intersection(disallow):
                usable = True
                break
        if not usable:
            continue
        lengths[edge_id] = max((float(lane.get("length", "0")) for lane in lanes), default=0.0)

    downstream: dict[str, set[str]] = defaultdict(set)
    upstream: dict[str, set[str]] = defaultdict(set)
    edge_ids = set(lengths)
    for connection in net_root.findall("connection"):
        source, target = connection.get("from", ""), connection.get("to", "")
        if source in edge_ids and target in edge_ids:
            downstream[source].add(target)
            upstream[target].add(source)
    return dict(downstream), dict(upstream), lengths


def _make_long_routes(net_path: Path, route_path: Path, target_m: float = EXTEND_ROUTE_METRES) -> tuple[Path, dict[str, Any]]:
    """Build longer runtime-only versions of the supplied route templates.

    Existing BMA flow probabilities and types stay intact. A temporary copy is
    edited so the repository's source route file and its provenance comments
    remain unchanged.
    """
    net_root = ET.parse(net_path).getroot()
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    route_root = ET.parse(route_path, parser=parser).getroot()
    downstream, upstream, lengths = _route_graph(net_root)
    report: dict[str, Any] = {"target_each_side_m": target_m, "routes": {}, "step_probability_adjustment": STEP_LENGTH}

    for route in route_root.findall("route"):
        route_id = route.get("id", "")
        edges = route.get("edges", "").split()
        if not route_id or not edges:
            continue
        missing = [edge_id for edge_id in edges if edge_id not in lengths]
        if missing:
            raise RuntimeError(f"Route {route_id} references missing network edge(s): {', '.join(missing)}")
        prefix: list[str] = []
        suffix: list[str] = []
        core = set(edges)
        if target_m > 0:
            upstream_path = _shortest_extension(upstream.get(edges[0], []), upstream, lengths, target_m, core, reverse=True)
            downstream_path = _shortest_extension(downstream.get(edges[-1], []), downstream, lengths, target_m, core)
            if upstream_path:
                prefix = upstream_path
            if downstream_path:
                suffix = downstream_path
        expanded = prefix + edges + suffix
        route.set("edges", " ".join(expanded))
        report["routes"][route_id] = {
            "original_edges": len(edges),
            "runtime_edges": len(expanded),
            "upstream_extension_m": round(sum(lengths.get(edge_id, 0.0) for edge_id in prefix), 1),
            "downstream_extension_m": round(sum(lengths.get(edge_id, 0.0) for edge_id in suffix), 1),
            "extended": bool(prefix and suffix),
        }

    # The checked-in probability values are per one simulated second. Convert
    # them to the selected half-second step without changing expected arrivals.
    for flow in route_root.findall("flow"):
        probability = flow.get("probability")
        if probability is None:
            continue
        try:
            value = min(1.0, max(0.0, float(probability)))
        except ValueError:
            continue
        flow.set("probability", f"{1.0 - (1.0 - value) ** STEP_LENGTH:.8f}")

    tempdir = Path(tempfile.mkdtemp(prefix="phaya-thai-live-"))
    output = tempdir / "runtime.rou.xml"
    ET.ElementTree(route_root).write(output, encoding="utf-8", xml_declaration=True)
    return output, report


def _network_metadata(net_path: Path, route_path: Path | None = None) -> dict[str, Any]:
    if not net_path.is_file():
        return {
            "label": "Phaya Thai OSM network unavailable",
            "kind": "osm",
            "traffic_light_count": 0,
            "intersections": [],
            "bounds": None,
            "edges": [],
            "source": "OpenStreetMap-derived SUMO network",
            "description": f"Network file not found: {net_path}",
        }

    root = ET.parse(net_path).getroot()
    route_edge_ids: set[str] = set()
    if route_path is not None and route_path.is_file():
        try:
            route_root = ET.parse(route_path).getroot()
            route_edge_ids = {
                edge_id
                for route in route_root.findall("route")
                for edge_id in (route.get("edges") or "").split()
            }
        except ET.ParseError:
            route_edge_ids = set()

    # Render a readable corridor map rather than serializing the full OSM
    # network (thousands of edges) on every API poll. Keep all route edges and
    # nearby roads within a 110 m envelope for visible junction approaches.
    route_points: list[tuple[float, float]] = []
    if route_edge_ids:
        for edge in root.findall("edge"):
            if edge.get("id") not in route_edge_ids:
                continue
            for lane in edge.findall("lane"):
                try:
                    route_points.extend(
                        (float(x), float(y))
                        for x, y in (token.split(",", 1) for token in (lane.get("shape") or "").split())
                    )
                except ValueError:
                    continue
    focus_bounds = None
    if route_points:
        focus_bounds = (
            min(point[0] for point in route_points) - 110.0,
            max(point[0] for point in route_points) + 110.0,
            min(point[1] for point in route_points) - 110.0,
            max(point[1] for point in route_points) + 110.0,
        )

    edge_drawables: list[dict[str, Any]] = []
    all_points: list[tuple[float, float]] = []
    lane_lookup: dict[str, dict[str, str]] = {}
    for edge in root.findall("edge"):
        edge_id = edge.get("id", "")
        if not edge_id or edge_id.startswith(":") or edge.get("function") == "internal":
            continue
        if focus_bounds is not None and edge_id not in route_edge_ids:
            shape_points: list[tuple[float, float]] = []
            for lane in edge.findall("lane"):
                try:
                    shape_points.extend(
                        (float(x), float(y))
                        for x, y in (token.split(",", 1) for token in (lane.get("shape") or "").split())
                    )
                except ValueError:
                    continue
            if not shape_points:
                continue
            min_x, max_x = min(x for x, _ in shape_points), max(x for x, _ in shape_points)
            min_y, max_y = min(y for _, y in shape_points), max(y for _, y in shape_points)
            if max_x < focus_bounds[0] or min_x > focus_bounds[1] or max_y < focus_bounds[2] or min_y > focus_bounds[3]:
                continue
        drivable_lines: list[list[tuple[float, float]]] = []
        for lane in edge.findall("lane"):
            lane_lookup[lane.get("id", "")] = lane.attrib
            allow = set((lane.get("allow") or "").split())
            disallow = set((lane.get("disallow") or "").split())
            if allow and allow <= {"pedestrian", "bicycle"}:
                continue
            if {"passenger", "motorcycle", "bus", "taxi", "truck", "delivery"} <= disallow:
                continue
            try:
                points = [(float(x), float(y)) for x, y in (token.split(",", 1) for token in (lane.get("shape") or "").split())]
            except ValueError:
                points = []
            if points:
                drivable_lines.append(points)
        if not drivable_lines:
            continue
        # Most SUMO lane shapes have the same point count. If they do not,
        # draw the first lane rather than inventing a mismatched centerline.
        if len({len(line) for line in drivable_lines}) == 1:
            count = len(drivable_lines[0])
            centerline = [
                (
                    sum(line[index][0] for line in drivable_lines) / len(drivable_lines),
                    sum(line[index][1] for line in drivable_lines) / len(drivable_lines),
                )
                for index in range(count)
            ]
        else:
            centerline = drivable_lines[0]
        # Keep browser JSON compact while retaining road curvature.
        if len(centerline) > 18:
            stride = (len(centerline) - 1) / 17
            centerline = [centerline[round(index * stride)] for index in range(18)]
        for point in centerline:
            all_points.append(point)
        edge_drawables.append({
            "id": edge_id,
            "from": edge.get("from"),
            "to": edge.get("to"),
            "shape": [[round(x, 2), round(y, 2)] for x, y in centerline],
            "lanes": len(drivable_lines),
        })

    programs = root.findall("tlLogic")
    controlled_edges: dict[str, set[str]] = defaultdict(set)
    for connection in root.findall("connection"):
        tls_id = connection.get("tl")
        if tls_id:
            controlled_edges[tls_id].add(connection.get("from", ""))
    junctions = [item for item in root.findall("junction") if item.get("type") == "traffic_light"]
    intersections = []
    for junction in junctions:
        junction_id = junction.get("id", "")
        matching = [item.get("id", "") for item in programs if item.get("id") == junction_id or junction_id in item.get("id", "").split("_")]
        intersections.append({
            "id": junction_id,
            "x": float(junction.get("x", "0")),
            "y": float(junction.get("y", "0")),
            "type": "traffic_light",
            "traffic_light": True,
            "tls_id": matching[0] if matching else None,
            "label": "SUMO signalized junction (phase plan generated by netconvert)",
        })

    corridor_intersections: list[dict[str, Any]] = []
    for group_index, group in enumerate(CORRIDOR_SIGNAL_GROUPS, start=1):
        group_ids = set(group["ids"])
        members = []
        for item in intersections:
            junction_tokens = set(item["id"].split("_"))
            tls_id = item.get("tls_id") or ""
            tls_tokens = set(tls_id.split("_"))
            if (
                item["id"] in group_ids
                or tls_id in group_ids
                or junction_tokens.intersection(group_ids)
                or tls_tokens.intersection(group_ids)
            ):
                members.append(item)
        if members:
            x = sum(item["x"] for item in members) / len(members)
            y = sum(item["y"] for item in members) / len(members)
        elif route_points:
            # Keep a group visible even if netconvert changes internal TLS IDs.
            x = sum(point[0] for point in route_points) / len(route_points)
            y = sum(point[1] for point in route_points) / len(route_points)
        else:
            continue
        corridor_intersections.append({
            "id": f"corridor_{group_index}",
            "corridor_index": group_index,
            "name": group["name"],
            "x": round(x, 2),
            "y": round(y, 2),
            "type": "traffic_light_complex",
            "traffic_light": True,
            "tls_ids": sorted({item["tls_id"] for item in members if item.get("tls_id")}),
            "member_count": len(members),
        })

    if focus_bounds is not None:
        bounds = {
            "minX": round(focus_bounds[0], 2),
            "maxX": round(focus_bounds[1], 2),
            "minY": round(focus_bounds[2], 2),
            "maxY": round(focus_bounds[3], 2),
        }
    elif all_points:
        bounds = {
            "minX": round(min(point[0] for point in all_points), 2),
            "maxX": round(max(point[0] for point in all_points), 2),
            "minY": round(min(point[1] for point in all_points), 2),
            "maxY": round(max(point[1] for point in all_points), 2),
        }
    else:
        bounds = None

    location = root.find("location")
    original_bounds = location.get("origBoundary") if location is not None else None
    net_kind = "actuated" if any(program.get("type") == "actuated" for program in programs) else "static"
    return {
        "label": "Phaya Thai OSM-derived road network",
        "kind": "osm",
        "traffic_light_count": len(junctions),
        "corridor_junction_count": len(corridor_intersections),
        "corridor_intersections": corridor_intersections,
        "signal_program_count": len(programs),
        "intersections": intersections,
        "bounds": bounds,
        "edges": edge_drawables,
        "source": f"OpenStreetMap-derived SUMO network · {net_path.name}",
        "source_file": str(net_path),
        "description": (
            f"Three physical signal complexes from the Phaya Thai south crossing through Sri Ayutthaya to Victory Monument; "
            f"{len(junctions)} SUMO TLS nodes are grouped into {len(corridor_intersections)} corridor junctions. "
            "Signal locations come from OSM tags, but phase durations are netconvert-generated, not observed timings."
        ),
        "coordinate_system": location.get("projParameter", "SUMO network coordinates") if location is not None else "SUMO metres",
        "original_geographic_bounds": original_bounds,
        "network_signal_mode": net_kind,
        "signal_plan_provenance": "Generated by SUMO netconvert; no observed signal phases or durations are included.",
        "pedestrian_signal_modelled": False,
        "motorcycle_only_signal_group_modelled": False,
        "controlled_edges": {key: sorted(value) for key, value in controlled_edges.items()},
        "map_focus": "Route corridor with nearby roads in a 110 m buffer.",
    }


def _finite_number(value: Any, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number between {low} and {high}")
    number = float(value)
    if not math.isfinite(number) or number < low or number > high:
        raise ValueError(f"{name} must be a number between {low} and {high}")
    return number


class SumoEngine:
    """TraCI connection owner and state snapshot provider."""

    def __init__(self, binary: str) -> None:
        self.binary = binary
        self.python_executable = os.environ.get("PYTHON_EXE", sys.executable)
        self.fixed_network = _env_path("SUMO_NETWORK_FILE", DEFAULT_FIXED_NETWORK)
        if "SUMO_NETWORK_FILE" in os.environ:
            self.actuated_network = _env_path("SUMO_RESPONSIVE_NETWORK_FILE", self.fixed_network)
        else:
            self.actuated_network = _env_path("SUMO_RESPONSIVE_NETWORK_FILE", DEFAULT_ACTUATED_NETWORK)
        self.ai_network = _env_path("SUMO_AI_NETWORK_FILE", DEFAULT_AI_NETWORK)
        self.route_file = _env_path("SUMO_ROUTE_FILE", DEFAULT_ROUTES)
        self.ai_report = _load_ai_report()
        self.ai_supported = self._ai_candidate_available()
        self.scenario = "baseline"
        self.seed = 1
        self.conn: Any = None
        self.state_lock = threading.Lock()
        self.commands: queue.Queue[tuple[str, dict[str, Any], threading.Event, list[Any]]] = queue.Queue()
        self.stop_event = threading.Event()
        self.status = "stopped"
        self.sim_time = 0.0
        self.error: str | None = TRACI_IMPORT_ERROR or None
        self.last_error: str | None = None
        self.network: dict[str, Any] = _network_metadata(self.fixed_network, self.route_file)
        self.route_report: dict[str, Any] = {}
        self.route_tempdir: Path | None = None
        self.tripinfo_path: Path | None = None
        comparison = self.ai_report.get("comparison", {})
        self.results: dict[str, dict[str, Any]] = {
            key: value for key, value in comparison.items()
            if key in {"baseline", "responsive", "ai_optimized"}
            and isinstance(value, dict)
        } if isinstance(comparison, dict) else {}
        self.vehicles_departed = 0
        self.completed_trips = 0
        self.phone_vehicle_id: str | None = None
        self.phone_vehicle_generation = 0
        self.phone_route_id: str | None = None
        self.drive = {"steer": 0.0, "throttle": 0.0, "brake": 0.0}
        self.stop_count = 0
        self.stopped: set[str] = set()
        self.spillback_events = 0
        self.spillback_active: set[str] = set()
        self.max_queue_m = 0.0
        self.queue_estimate_notes = "Estimated from stopped vehicles on signal approaches; not detector measurements."
        self.seed = 1
        self.snapshot = self._empty_snapshot()
        self._update_static_state()
        self.worker = threading.Thread(target=self._worker_loop, name="phaya-sumo-owner", daemon=True)
        self.worker.start()

    def _ai_candidate_available(self) -> bool:
        return (
            self.ai_network.is_file()
            and self.ai_report.get("status") == "selected"
            and isinstance(self.ai_report.get("comparison"), dict)
            and isinstance(self.ai_report.get("comparison", {}).get("ai_optimized"), dict)
        )

    def _scenario_network(self, scenario: str) -> Path:
        if scenario == "responsive":
            return self.actuated_network
        if scenario == "ai_optimized":
            return self.ai_network
        return self.fixed_network

    def _ai_reason(self) -> str:
        return str(self.ai_report.get("reason") or "No guardrail-passing simulation-search candidate is available for this corridor.")

    def _config_error(self, scenario: str) -> str | None:
        network = self._scenario_network(scenario)
        if not network.is_file():
            return f"SUMO network file not found: {network}. Check SUMO_NETWORK_FILE or the converted OSM network."
        if not self.route_file.is_file():
            return f"SUMO route file not found: {self.route_file}. Check SUMO_ROUTE_FILE."
        if not Path(self.binary).is_file() and shutil.which(self.binary) is None:
            return f"SUMO executable not found: {self.binary}. Check SUMO_BINARY or SUMO_HOME."
        if traci is None:
            return TRACI_IMPORT_ERROR or "TraCI is unavailable. Check SUMO_HOME\\tools."
        return None

    def _empty_snapshot(self) -> dict[str, Any]:
        return {
            "connected": False,
            "running": False,
            "sim_time": 0.0,
            "scenario": self.scenario,
            "vehicles": [],
            "pedestrians": [],
            "phone_vehicle_id": None,
            "drive_available": False,
            "signal": {
                "phase": None,
                "label": "No active SUMO signal",
                "vehicle_state": "red",
                "pedestrian_state": "not modeled",
                "remaining_s": None,
                "ped_calls": None,
                "ped_waiting": None,
            },
            "metrics": {
                "mean_delay_s": None,
                "p95_delay_s": None,
                "stops": 0,
                "max_queue_m": None,
                "spillback_events": None,
                "bus_delay_s": None,
                "ped_wait_s": None,
                "ped_p95_wait_s": None,
                "ped_waiting": None,
                "bus_trips": None,
                "notes": self.queue_estimate_notes,
            },
            "network": json.loads(json.dumps(self.network)),
            "scenarios": {
                "baseline": {"supported": True},
                "responsive": {"supported": True},
                "ai_optimized": {"supported": self.ai_supported, **({} if self.ai_supported else {"reason": self._ai_reason()})},
                "proposal": {"supported": False, "reason": PROPOSAL_REASON},
            },
            "data_provenance": self._provenance(),
            "results": json.loads(json.dumps(self.results)),
            "error": self.error,
        }

    def _provenance(self) -> dict[str, Any]:
        reference = {
            "id": "bma_mhorleng_2026-10-27_am",
            "source": "Traffic volume data/Oct2026.xlsx",
            "source_url": "https://traffic.bangkok.go.th/re_intersection/intersection/intersection.html",
            "site": "Mhorleng intersection",
            "date": "27 October 2026",
            "period": "07:00–09:00",
            "observed_total": 9653,
            "classes": {
                "passenger_cars": 7338,
                "vans_pickups": 2016,
                "large_buses": 148,
                "trucks": 86,
                "three_wheelers": 65,
            },
            "motorcycles_imputed": 6435,
            "site_match": False,
            "note": "Proxy profile only; the Mhorleng count site is about 880 m from the nearest modeled signal. Motorcycles are imputed, not observed.",
        }
        bma_2021_source = "https://traffic.bangkok.go.th/TrafficINFO/TrafficStat/015.pdf"
        bma_2021_profiles = [
            {
                "id": "bma_2021_victory_inbound_am",
                "source": "BMA 2021 intersection traffic-count report, p. 52",
                "source_url": bma_2021_source,
                "site": "Victory Monument · inbound (#213)",
                "date": "5 November 2021",
                "period": "07:00–09:00",
                "observed_total": 13990,
                "classes": {"passenger_cars": 10869, "vans_pickups": 2328, "large_buses": 600, "small_buses": 109, "trucks": 53, "three_wheelers": 31},
                "motorcycles_imputed": None,
                "site_match": False,
                "note": "Historical BMA count reference, not calibrated model input. Aggregate approach count; no motorcycle or pedestrian class and no signal timings.",
            },
            {
                "id": "bma_2021_victory_outbound_am",
                "source": "BMA 2021 intersection traffic-count report, p. 53",
                "source_url": bma_2021_source,
                "site": "Victory Monument · outbound (#214)",
                "date": "5 November 2021",
                "period": "07:00–09:00",
                "observed_total": 9938,
                "classes": {"passenger_cars": 7610, "vans_pickups": 1639, "large_buses": 500, "small_buses": 95, "trucks": 33, "three_wheelers": 61},
                "motorcycles_imputed": None,
                "site_match": False,
                "note": "Historical BMA count reference, not calibrated model input. Aggregate approach count; no motorcycle or pedestrian class and no signal timings.",
            },
            {
                "id": "bma_2021_phaya_thai_sri_ayutthaya_am",
                "source": "BMA 2021 intersection traffic-count report, p. 59",
                "source_url": bma_2021_source,
                "site": "Phaya Thai Road × Sri Ayutthaya Road (#240)",
                "date": "8–9 December 2021 (approach/date mapping unclear)",
                "period": "07:00–09:00",
                "observed_total": 18839,
                "classes": {"passenger_cars": 15493, "vans_pickups": 2918, "large_buses": 194, "small_buses": 28, "trucks": 105, "three_wheelers": 101},
                "motorcycles_imputed": None,
                "site_match": False,
                "note": "Historical BMA count reference, not calibrated model input. PDF date markers are not clearly tied to this approach; counts are aggregate, with no motorcycle or pedestrian class or signal timings.",
            },
            {
                "id": "bma_2021_phaya_thai_ratchathewi_phetchaburi_am",
                "source": "BMA 2021 intersection traffic-count report, p. 60",
                "source_url": bma_2021_source,
                "site": "Phaya Thai Road × Ratchathewi / Phetchaburi (#246)",
                "date": "16–17 December 2021 (approach/date mapping unclear)",
                "period": "07:00–09:00",
                "observed_total": 16177,
                "classes": {"passenger_cars": 12950, "vans_pickups": 2622, "large_buses": 340, "small_buses": 22, "trucks": 121, "three_wheelers": 122},
                "motorcycles_imputed": None,
                "site_match": False,
                "note": "Historical BMA count reference, not calibrated model input. PDF date markers are not clearly tied to this approach; counts are aggregate, with no motorcycle or pedestrian class or signal timings.",
            },
        ]
        return {
            "live_sensor_data": False,
            "vehicle_demand": "Historical BMA Mhorleng counts from 27 Oct 2026 (07:00–09:00), used as stochastic simulated flows.",
            "site_mismatch": "The BMA count site is about 880 m from the nearest OSM-tagged vehicle signal; demand is a proxy, not a matched junction count.",
            "motorcycles": "40% motorcycle share is imputed from the existing prototype assumption; BMA workbook does not report motorcycle counts.",
            "pedestrians": "No pedestrian count or person flows are included; pedestrian wait metrics are unavailable.",
            "signal_plan": "Static/actuated phases are generated by netconvert from OSM geometry/tags; they are not measured signal timings.",
            "route_allocation": "Observed Mhorleng totals are split evenly between two full corridor directions. This is an assumption because the count site is not on this corridor.",
            "reference": reference,
            "reference_profiles": [reference, *bma_2021_profiles],
            "public_alternatives": [
                {
                    "title": "BMA monthly intersection traffic-volume archive",
                    "url": "https://traffic.bangkok.go.th/re_intersection/intersection/intersection.html",
                    "description": "Official Bangkok traffic-volume page, separate from data.go.th; monthly XLSX/PDF archives are listed from 2016 to present.",
                },
                {
                    "title": "BMA 2021 intersection traffic-count report",
                    "url": "https://traffic.bangkok.go.th/TrafficINFO/TrafficStat/015.pdf",
                    "year": 2021,
                    "description": "Includes named Phaya Thai/Ratchathewi/Phetchaburi and Victory Monument records, vehicle classes, and time windows; no motorcycle/pedestrian counts or signal timings.",
                },
            ],
        }

    def _update_static_state(self) -> None:
        self.error = self._config_error(self.scenario)
        self.network = _network_metadata(self._scenario_network(self.scenario), self.route_file)
        self.snapshot = self._empty_snapshot()

    def get_state(self, include_network: bool = True) -> dict[str, Any]:
        with self.state_lock:
            state = json.loads(json.dumps(self.snapshot))
        if not include_network:
            state.pop("network", None)
        state["connected"] = self.conn is not None
        state["running"] = self.status == "running"
        state["sim_time"] = round(self.sim_time, 2)
        state["scenario"] = self.scenario
        state["phone_vehicle_id"] = self.phone_vehicle_id
        state["drive_available"] = bool(self.conn is not None and self.phone_vehicle_id)
        state["error"] = self.error
        state["data_provenance"] = self._provenance()
        state["scenarios"] = {
            "baseline": {"supported": True},
            "responsive": {"supported": True},
            "ai_optimized": {"supported": self.ai_supported, **({} if self.ai_supported else {"reason": self._ai_reason()})},
            "proposal": {"supported": False, "reason": PROPOSAL_REASON},
        }
        state["results"] = json.loads(json.dumps(self.results))
        if self.route_report:
            state["route_report"] = self.route_report
        return state

    def _dispatch(self, command: str, values: dict[str, Any] | None = None) -> dict[str, Any]:
        if not self.worker.is_alive():
            raise RuntimeError("SUMO owner thread has stopped.")
        event = threading.Event()
        result: list[Any] = []
        self.commands.put((command, values or {}, event, result))
        if not event.wait(timeout=30):
            raise RuntimeError("SUMO did not respond to the command within 30 seconds.")
        if result and isinstance(result[0], Exception):
            raise result[0]
        return self.get_state()

    def control(self, action: str, values: dict[str, Any]) -> dict[str, Any]:
        if action not in {"start", "pause", "resume", "reset", "scenario"}:
            raise ValueError("action must be start, pause, resume, reset, or scenario")
        scenario = values.get("scenario")
        if scenario is not None and scenario not in {"baseline", "responsive", "ai_optimized", "proposal"}:
            raise ValueError("scenario must be baseline, responsive, ai_optimized, or proposal")
        if scenario == "proposal":
            raise RuntimeError(PROPOSAL_REASON)
        if scenario == "ai_optimized" and not self.ai_supported:
            raise RuntimeError(self._ai_reason())
        seed_value = values.get("seed", self.seed)
        if isinstance(seed_value, bool) or not isinstance(seed_value, (int, float)) or int(seed_value) < 1:
            raise ValueError("seed must be a positive integer")
        return self._dispatch(action, {"scenario": scenario, "seed": int(seed_value)})

    def set_drive(self, values: dict[str, Any]) -> dict[str, Any]:
        normalized = {
            "steer": _finite_number(values.get("steer", 0), "steer", -1.0, 1.0),
            "throttle": _finite_number(values.get("throttle", 0), "throttle", 0.0, 1.0),
            "brake": _finite_number(values.get("brake", 0), "brake", 0.0, 1.0),
        }
        return self._dispatch("drive", normalized)

    def _clear_connection(self) -> None:
        self.status = "stopped"
        if self.conn is not None:
            try:
                self.conn.close(wait=True)
            except Exception:
                pass
            self.conn = None
        if self.route_tempdir is not None:
            shutil.rmtree(self.route_tempdir, ignore_errors=True)
            self.route_tempdir = None
            self.tripinfo_path = None

    def _start(self, scenario: str | None = None, seed: int | None = None) -> None:
        if scenario:
            if scenario == "proposal":
                raise RuntimeError(PROPOSAL_REASON)
            self.scenario = scenario
        if seed:
            self.seed = seed
        error = self._config_error(self.scenario)
        if error:
            self.error = error
            self._update_static_state()
            raise RuntimeError(error)
        if self.conn is not None:
            if self.status == "paused":
                self.status = "running"
                self.error = None
                return
            if self.status == "running":
                return

        self._clear_connection()
        net_path = self._scenario_network(self.scenario)
        try:
            runtime_route, self.route_report = _make_long_routes(net_path, self.route_file)
            self.route_tempdir = runtime_route.parent
            self.network = _network_metadata(net_path, self.route_file)
            self.tripinfo_path = runtime_route.parent / "tripinfo.xml"
            command = [
                self.binary,
                "-n", str(net_path),
                "-r", str(runtime_route),
                "--step-length", str(STEP_LENGTH),
                "--end", str(SIMULATION_END),
                "--tripinfo-output", str(self.tripinfo_path),
                "--seed", str(self.seed),
                "--lateral-resolution", "0.8",
                "--collision.check-junctions", "true",
                "--collision.action", "warn",
                "--no-step-log", "true",
                "--duration-log.disable", "true",
                "--time-to-teleport", "300",
            ]
            if Path(self.binary).name.lower().startswith("sumo-gui"):
                command.extend(["--start", "--delay", "0"])
            label = "phaya-thai-live"
            # Keep configuration failures fast and visible; TraCI otherwise
            # retries a blocked/unreachable local socket for up to a minute.
            traci_port = os.environ.get("SUMO_TRACI_PORT")
            start_options: dict[str, Any] = {"label": label, "verbose": False, "numRetries": 5}
            if traci_port:
                start_options["port"] = int(traci_port)
            traci.start(command, **start_options)  # type: ignore[union-attr]
            self.conn = traci.getConnection(label)  # type: ignore[union-attr]
            self.sim_time = 0.0
            self.status = "running"
            self.error = None
            self.last_error = None
            self.phone_vehicle_id = None
            self.phone_vehicle_generation = 0
            self.phone_route_id = self._choose_phone_route()
            self.drive = {"steer": 0.0, "throttle": 0.0, "brake": 0.0}
            self.stop_count = 0
            self.stopped.clear()
            self.spillback_events = 0
            self.spillback_active.clear()
            self.max_queue_m = 0.0
            self.vehicles_departed = 0
            self.completed_trips = 0
            self._inject_phone_vehicle()
            self.snapshot = self._build_snapshot()
        except Exception as exc:
            self._clear_connection()
            message = f"Could not start SUMO/TraCI: {exc}"
            self.status = "error"
            self.error = message
            self._update_static_state()
            self.error = message
            self.snapshot["error"] = message
            raise RuntimeError(message) from exc

    def _choose_phone_route(self) -> str | None:
        try:
            root = ET.parse(self.route_file).getroot()
        except Exception:
            return None
        routes = {item.get("id", ""): item.get("edges", "") for item in root.findall("route")}
        for flow in root.findall("flow"):
            if flow.get("type") == "motorcycle" and flow.get("route") in routes:
                return flow.get("route")
        return next(iter(routes), None)

    def _inject_phone_vehicle(self) -> None:
        if self.conn is None or not self.phone_route_id:
            return
        self.phone_vehicle_generation += 1
        vehicle_id = f"{PHONE_VEHICLE_PREFIX}_{self.phone_vehicle_generation}"
        try:
            self.conn.vehicle.add(
                vehicle_id,
                self.phone_route_id,
                typeID="motorcycle",
                depart="now",
                departLane="best",
                departSpeed="0",
            )
            self.phone_vehicle_id = vehicle_id
        except Exception as exc:
            self.phone_vehicle_id = None
            self.last_error = f"Phone-controlled motorcycle could not be added: {exc}"

    def _run_command(self, action: str, values: dict[str, Any]) -> None:
        if action == "start":
            self._start(values.get("scenario"), values.get("seed"))
        elif action == "pause":
            if self.conn is None:
                raise RuntimeError("SUMO is not connected. Start the simulation first.")
            self.status = "paused"
        elif action == "resume":
            if self.conn is None:
                raise RuntimeError("SUMO is not connected. Start the simulation first.")
            self.status = "running"
            self.error = None
        elif action == "reset":
            was_connected = self.conn is not None
            self._clear_connection()
            self.sim_time = 0.0
            self.phone_vehicle_id = None
            self.drive = {"steer": 0.0, "throttle": 0.0, "brake": 0.0}
            self.stop_count = 0
            self.stopped.clear()
            self.spillback_events = 0
            self.spillback_active.clear()
            self.max_queue_m = 0.0
            self.error = None
            self.route_report = {}
            self._update_static_state()
            if was_connected:
                self._start(values.get("scenario") or self.scenario, values.get("seed", self.seed))
        elif action == "scenario":
            was_connected = self.conn is not None
            self._clear_connection()
            self.scenario = values.get("scenario") or "baseline"
            self.sim_time = 0.0
            self.drive = {"steer": 0.0, "throttle": 0.0, "brake": 0.0}
            self.error = None
            self.route_report = {}
            self._update_static_state()
            if was_connected:
                self._start(self.scenario, values.get("seed", self.seed))
        elif action == "drive":
            if self.conn is None or not self.phone_vehicle_id:
                raise RuntimeError("No phone-controlled motorcycle is available. Start the simulation first.")
            self.drive = values
            self._apply_drive()

    def _worker_loop(self) -> None:
        while not self.stop_event.is_set():
            timeout = STEP_LENGTH if self.status == "running" and self.conn is not None else 0.25
            try:
                action, values, event, result = self.commands.get(timeout=timeout)
            except queue.Empty:
                if self.status == "running" and self.conn is not None:
                    try:
                        self._step()
                    except Exception as exc:
                        self.last_error = f"SUMO/TraCI step failed: {exc}"
                        self.error = self.last_error
                        self.status = "error"
                continue
            try:
                self._run_command(action, values)
                result.append(True)
            except Exception as exc:
                result.append(exc)
            finally:
                event.set()

    def _step(self) -> None:
        if self.conn is None:
            return
        self.conn.simulationStep()
        self.sim_time = float(self.conn.simulation.getTime())
        try:
            self.vehicles_departed += sum(
                1 for vehicle_id in self.conn.simulation.getDepartedIDList()
                if not vehicle_id.startswith(PHONE_VEHICLE_PREFIX)
            )
            self.completed_trips += sum(
                1 for vehicle_id in self.conn.simulation.getArrivedIDList()
                if not vehicle_id.startswith(PHONE_VEHICLE_PREFIX)
            )
        except Exception:
            pass
        self._apply_drive()
        if self.phone_vehicle_id not in self.conn.vehicle.getIDList():
            # Keep the phone demo usable after the controlled route reaches its
            # destination; unique IDs avoid reusing SUMO's retired vehicle ID.
            self.phone_vehicle_id = None
            if self.sim_time < SIMULATION_END - 1.0:
                self._inject_phone_vehicle()
        if self.sim_time >= SIMULATION_END:
            self.status = "finished"
            self._record_completed_run()
        self.snapshot = self._build_snapshot()

    def _record_completed_run(self) -> None:
        if self.tripinfo_path is None or not self.tripinfo_path.is_file():
            return
        try:
            tripinfo = ET.parse(self.tripinfo_path).getroot()
        except (ET.ParseError, OSError):
            return
        trips = [
            item for item in tripinfo.findall("tripinfo")
            if not (item.get("id") or "").startswith(PHONE_VEHICLE_PREFIX)
        ]
        delay_values = []
        bus_delay_values = []
        for item in trips:
            try:
                delay = max(0.0, float(item.get("timeLoss", "0")))
            except ValueError:
                continue
            delay_values.append(delay)
            if item.get("vType") == "bus":
                bus_delay_values.append(delay)
        if not trips:
            return
        self.results[self.scenario] = {
            "status": f"Recorded · seed {self.seed} · completed trips",
            "seed": self.seed,
            "mean_delay_s": round(sum(delay_values) / len(delay_values), 1) if delay_values else None,
            "p95_delay_s": self._percentile95(delay_values) if delay_values else None,
            "stops": self.stop_count,
            "max_queue_m": round(self.max_queue_m, 1),
            "spillback_events": self.spillback_events,
            "bus_delay_s": round(sum(bus_delay_values) / len(bus_delay_values), 1) if bus_delay_values else None,
            "ped_wait_s": None,
            "completed_trips": len(trips),
            "vehicles_departed": self.vehicles_departed,
        }

    def _apply_drive(self) -> None:
        if self.conn is None or not self.phone_vehicle_id:
            return
        vehicle_id = self.phone_vehicle_id
        try:
            if vehicle_id not in self.conn.vehicle.getIDList():
                return
            throttle, brake, steer = self.drive["throttle"], self.drive["brake"], self.drive["steer"]
            if throttle > 0.001 or brake > 0.001:
                accel = throttle * 2.8 - brake * 6.0
                self.conn.vehicle.setAcceleration(vehicle_id, accel, STEP_LENGTH)
            else:
                self.conn.vehicle.setSpeed(vehicle_id, -1)
            if abs(steer) > 0.02:
                # SUMO's sublane model keeps the vehicle inside its lane while
                # giving the phone wheel a visible, continuous lateral effect.
                lateral = max(-0.4, min(0.4, steer * 0.4))
                self.conn.vehicle.setLateralLanePosition(vehicle_id, lateral)
        except Exception as exc:
            self.last_error = f"Phone control update failed: {exc}"

    @staticmethod
    def _percentile95(values: list[float]) -> float | None:
        if not values:
            return None
        values.sort()
        return values[min(len(values) - 1, math.ceil(0.95 * len(values)) - 1)]

    def _signal_snapshot(self) -> dict[str, Any]:
        if self.conn is None:
            return self._empty_snapshot()["signal"]
        try:
            tls_ids = list(self.conn.trafficlight.getIDList())
            if not tls_ids:
                return {
                    "phase": None,
                    "label": "No traffic-light program in the selected network",
                    "vehicle_state": "red",
                    "pedestrian_state": "not modeled",
                    "remaining_s": None,
                    "ped_calls": None,
                    "ped_waiting": None,
                }
            # Prioritize the main joined OSM signal with the most controlled links.
            controlled = self.network.get("controlled_edges", {})
            tls_id = max(tls_ids, key=lambda item: len(controlled.get(item, [])))
            phase_index = int(self.conn.trafficlight.getPhase(tls_id))
            raw_state = self.conn.trafficlight.getRedYellowGreenState(tls_id)
            program = self.conn.trafficlight.getProgram(tls_id)
            next_switch = float(self.conn.trafficlight.getNextSwitch(tls_id))
            remaining = max(0.0, next_switch - self.sim_time)
            lowered = raw_state.lower()
            if "g" in lowered:
                vehicle_state = "green"
            elif "y" in lowered:
                vehicle_state = "yellow"
            else:
                vehicle_state = "red"
            return {
                "id": tls_id,
                "phase": f"{program}:{phase_index}",
                "label": f"SUMO-generated {program} signal · {vehicle_state}",
                "vehicle_state": vehicle_state,
                "pedestrian_state": "not modeled",
                "remaining_s": round(remaining, 1),
                "raw_state": raw_state,
                "ped_calls": None,
                "ped_waiting": None,
            }
        except Exception as exc:
            return {
                "phase": None,
                "label": f"Signal telemetry unavailable: {exc}",
                "vehicle_state": "red",
                "pedestrian_state": "not modeled",
                "remaining_s": None,
                "ped_calls": None,
                "ped_waiting": None,
            }

    def _build_snapshot(self) -> dict[str, Any]:
        if self.conn is None:
            return self._empty_snapshot()
        vehicle_ids = list(self.conn.vehicle.getIDList())
        vehicles: list[dict[str, Any]] = []
        delays: list[float] = []
        bus_delays: list[float] = []
        persons: list[dict[str, Any]] = []
        stopped_lanes: dict[str, list[float]] = defaultdict(list)
        tls_approaches: set[str] = set()
        for value in self.network.get("controlled_edges", {}).values():
            tls_approaches.update(value)

        for vehicle_id in vehicle_ids:
            try:
                x, y = self.conn.vehicle.getPosition(vehicle_id)
                vtype = self.conn.vehicle.getTypeID(vehicle_id)
                speed = float(self.conn.vehicle.getSpeed(vehicle_id))
                delay = float(self.conn.vehicle.getTimeLoss(vehicle_id))
                road_id = self.conn.vehicle.getRoadID(vehicle_id)
                lane_id = self.conn.vehicle.getLaneID(vehicle_id)
                lane_pos = float(self.conn.vehicle.getLanePosition(vehicle_id))
                angle = float(self.conn.vehicle.getAngle(vehicle_id))
                lane_len = float(self.conn.lane.getLength(lane_id)) if lane_id else 0.0
                vehicle_length = float(self.conn.vehicle.getLength(vehicle_id))
                is_phone_vehicle = vehicle_id.startswith(PHONE_VEHICLE_PREFIX)
                if not is_phone_vehicle:
                    delays.append(delay)
                    if vtype == "bus":
                        bus_delays.append(delay)
                is_stopped = speed < 0.1
                if is_stopped and not is_phone_vehicle:
                    if vehicle_id not in self.stopped:
                        self.stop_count += 1
                        self.stopped.add(vehicle_id)
                    if road_id in tls_approaches and lane_len - lane_pos <= 300.0:
                        stopped_lanes[lane_id].append(max(0.0, lane_len - lane_pos + vehicle_length))
                elif not is_stopped:
                    self.stopped.discard(vehicle_id)
                vehicles.append({
                    "id": vehicle_id,
                    "type": vtype,
                    "x": round(float(x), 2),
                    "y": round(float(y), 2),
                    "angle": round(angle, 1),
                    "speed": round(speed, 2),
                })
            except Exception:
                continue

        queue_by_lane = {lane_id: max(values) for lane_id, values in stopped_lanes.items() if values}
        current_max_queue = max(queue_by_lane.values(), default=0.0)
        self.max_queue_m = max(self.max_queue_m, current_max_queue)
        current_spillback = {lane_id for lane_id, value in queue_by_lane.items() if value >= 80.0}
        self.spillback_events += len(current_spillback - self.spillback_active)
        self.spillback_active = current_spillback

        signal = self._signal_snapshot()
        network_snapshot = json.loads(json.dumps(self.network))
        for junction in network_snapshot.get("intersections", []):
            tls_id = junction.get("tls_id")
            if tls_id == signal.get("id"):
                junction["phase_state"] = signal.get("vehicle_state")

        network_snapshot["description"] = (
            f"OSM-derived network with {network_snapshot.get('traffic_light_count', 0)} traffic-light junctions. "
            f"The active signal plan is SUMO-generated ({network_snapshot.get('network_signal_mode', 'unknown')}); "
            "there are no observed pedestrian phases or live detector feeds."
        )
        pedestrian_present = False
        try:
            for person_id in self.conn.person.getIDList():
                x, y = self.conn.person.getPosition(person_id)
                wait = float(self.conn.person.getWaitingTime(person_id))
                persons.append({"id": person_id, "x": round(float(x), 2), "y": round(float(y), 2), "waiting": wait > 0, "violating": None})
                pedestrian_present = True
        except Exception:
            pass

        return {
            "connected": True,
            "running": self.status == "running",
            "sim_time": round(self.sim_time, 2),
            "scenario": self.scenario,
            "vehicles": vehicles,
            "pedestrians": persons,
            "phone_vehicle_id": self.phone_vehicle_id,
            "drive_available": bool(self.phone_vehicle_id),
            "signal": signal,
            "metrics": {
                "mean_delay_s": round(sum(delays) / len(delays), 1) if delays else None,
                "p95_delay_s": self._percentile95(delays),
                "stops": self.stop_count,
                "max_queue_m": round(self.max_queue_m, 1) if queue_by_lane else None,
                "spillback_events": self.spillback_events if queue_by_lane else None,
                "bus_delay_s": round(sum(bus_delays) / len(bus_delays), 1) if bus_delays else None,
                "ped_wait_s": None if not pedestrian_present else 0.0,
                "ped_p95_wait_s": None,
                "ped_waiting": None if not pedestrian_present else sum(1 for person in persons if person["waiting"]),
                "bus_trips": len(bus_delays),
                "vehicles_departed": self.vehicles_departed,
                "completed_trips": self.completed_trips,
                "vehicles_in_network": sum(1 for item in vehicles if not item["id"].startswith(PHONE_VEHICLE_PREFIX)),
                "notes": self.queue_estimate_notes,
            },
            "network": network_snapshot,
            "data_provenance": self._provenance(),
            "results": json.loads(json.dumps(self.results)),
            "error": self.error or self.last_error,
        }

    def close(self) -> None:
        self.stop_event.set()
        self.commands.put(("__shutdown__", {}, threading.Event(), []))
        self.worker.join(timeout=2)
        self._clear_connection()


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "PhayaThaiTraCIBridge/1.0"

    @property
    def engine(self) -> SumoEngine:
        return self.server.engine  # type: ignore[attr-defined,no-any-return]

    def _headers(self, status: int, body: bytes, content_type: str = "application/json; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._headers(status, body)

    def _read_json(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Invalid Content-Length") from exc
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError(f"Request body must be at most {MAX_BODY_BYTES} bytes")
        try:
            decoded = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Request body must be valid JSON") from exc
        if not isinstance(decoded, dict):
            raise ValueError("Request JSON must be an object")
        return decoded

    def do_GET(self) -> None:  # noqa: N802
        request = urlsplit(self.path)
        path = request.path.rstrip("/") or "/"
        if path == "/api/state":
            query = parse_qs(request.query)
            include_network = query.get("include_network", ["1"])[0].lower() not in {"0", "false", "no"}
            self._json(200, self.engine.get_state(include_network=include_network))
            return
        if path == "/api/health":
            bind_host, bind_port = self.server.server_address[:2]
            self._json(200, {
                "ok": not bool(self.engine.error),
                "python": sys.version.split()[0],
                "python_executable": self.engine.python_executable,
                "sumo_home": str(SUMO_HOME),
                "traci_imported": traci is not None,
                "sumo_binary": self.engine.binary,
                "configuration_error": self.engine.error,
                "listen_address": f"{bind_host}:{bind_port}",
                "phone_url": _phone_controller_url(str(bind_host), int(bind_port)),
            })
            return
        if path == "/":
            self.send_response(302)
            self.send_header("Location", "/control-room.html")
            self.end_headers()
            return
        self._serve_viewer(path)

    def _serve_viewer(self, request_path: str) -> None:
        path = unquote(request_path)
        if path.startswith("/viewer/"):
            relative = path[len("/viewer/"):]
        else:
            relative = path.lstrip("/")
        if not relative:
            relative = "control-room.html"
        candidate = (VIEWER_DIR / relative).resolve()
        try:
            candidate.relative_to(VIEWER_DIR.resolve())
        except ValueError:
            self._json(403, {"error": "Forbidden path"})
            return
        if not candidate.is_file():
            self._json(404, {"error": f"Viewer file not found: {relative}"})
            return
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if content_type in ("text/html", "text/css", "application/javascript", "text/javascript"):
            content_type += "; charset=utf-8"
        body = candidate.read_bytes()
        self._headers(200, body, content_type)

    def do_POST(self) -> None:  # noqa: N802
        path = urlsplit(self.path).path.rstrip("/")
        if path not in {"/api/control", "/api/drive"}:
            self._json(404, {"error": "Not found"})
            return
        try:
            payload = self._read_json()
            if path == "/api/drive":
                state = self.engine.set_drive(payload)
            else:
                action = payload.get("action")
                if not isinstance(action, str):
                    raise ValueError("action must be a string")
                state = self.engine.control(action, payload)
            self._json(200, state)
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
        except RuntimeError as exc:
            status = 409 if "not modeled" in str(exc).lower() or "proposal" in str(exc).lower() or "pedestrian" in str(exc).lower() or "motorcycle-only" in str(exc).lower() else 503
            self._json(status, {"error": str(exc), "state": self.engine.get_state()})
        except Exception as exc:
            self._json(500, {"error": f"Unexpected bridge error: {exc}"})

    def log_message(self, fmt: str, *args: Any) -> None:
        print(f"[{self.log_date_time_string()}] {fmt % args}")


class BridgeHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], engine: SumoEngine):
        super().__init__(address, ApiHandler)
        self.engine = engine


def _local_ipv4() -> str | None:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 80))
            return sock.getsockname()[0]
    except OSError:
        return None


def _phone_controller_url(bind_host: str, port: int) -> str | None:
    if bind_host in {"127.0.0.1", "localhost", "::1"}:
        return None
    host = _local_ipv4() if bind_host in {"0.0.0.0", "::"} else bind_host
    return f"http://{host}:{port}/controller.html" if host else None


def main() -> None:
    parser = argparse.ArgumentParser(description="Serve the Phaya Thai OSM SUMO control room.")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (0.0.0.0 allows your phone on the same Wi-Fi).")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    engine = SumoEngine(_sumo_binary())
    server = BridgeHTTPServer((args.host, args.port), engine)
    print(f"Control room: http://127.0.0.1:{args.port}/control-room.html")
    phone_url = _phone_controller_url(args.host, args.port)
    print(f"Phone controller: {phone_url or 'unavailable (server is loopback-only or no IPv4 interface was found)'}")
    print(f"Health: http://127.0.0.1:{args.port}/api/health")
    if engine.error:
        print(f"Setup status: {engine.error}")
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nStopping local SUMO bridge…")
    finally:
        server.server_close()
        engine.close()


if __name__ == "__main__":
    main()

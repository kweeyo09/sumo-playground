"""Local live SUMO API for the SafeCross schematic crossing model.

Run from any working directory with:
    python live_server.py --host 0.0.0.0 --port 8765

The API owns a single TraCI simulation. It is a live model, not the saved-frame
viewer and not the Phaya Thai OSM network. The road geometry is the 600 m
schematic arterial in signal_60.net.xml. See /api/state.network for metadata.

Endpoints:
    GET  /api/state
    POST /api/control  {"action":"start"|"pause"|"reset"|"scenario",
                        "scenario":"baseline"|"proposal"|"responsive"}
    POST /api/drive    {"steer":-1..1,"throttle":0..1,"brake":0..1}

For proposal and baseline comparisons, route flows use an explicit simulation
assumption: motorcycle flows are assigned to lane 1, cars/taxis to lane 2,
and buses to lane 3 in each direction. Lane 0 is the sidewalk in this network.
This is not a claim about real Bangkok lane markings or traffic law.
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
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit


SUMO_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SUMO_DIR.parent
VIEWER_DIR = PROJECT_DIR / "viewer"
NETWORK_FILE = SUMO_DIR / "signal_60.net.xml"
DEMAND_FILE = SUMO_DIR / "demand.rou.xml"
SENSOR_FILE = SUMO_DIR / "sensors.add.xml"
GUI_SETTINGS_FILE = SUMO_DIR / "gui.view.xml"
STEP_LENGTH = 0.5
SIM_END = 3900
WARMUP_SECONDS = 300
EGO_ID = "phone_moto"
TRAFFIC_LIGHT_ID = "C"
MAX_BODY_BYTES = 16_384

SCENARIOS: dict[str, dict[str, Any]] = {
    "baseline": {
        "label": "Fixed-time crossing baseline",
        "policy": "fixed_time",
        "vehicle_green_s": 94.0,
        "walk_s": 10.0,
        "clearance_s": 12.0,
    },
    "proposal": {
        "label": "Motorcycle lead + earlier, longer pedestrian clearance",
        "policy": "motorcycle_lead",
        "vehicle_green_s": 91.0,
        "walk_s": 7.0,
        "clearance_s": 15.0,
        "motorcycle_lead_s": 3.0,
    },
    "responsive": {
        "label": "Sensor-actuated pedestrian crossing",
        "policy": "sensor_actuated",
        "vehicle_green_s": 94.0,
        "walk_s": 7.0,
        "clearance_s": 12.0,
    },
}

try:
    sumo_home = os.environ.get("SUMO_HOME")
    if sumo_home:
        sumo_tools = Path(sumo_home) / "tools"
        if sumo_tools.is_dir() and str(sumo_tools) not in sys.path:
            sys.path.insert(0, str(sumo_tools))
    import traci  # type: ignore[import-not-found]
except Exception as exc:  # Keep HTTP available so /api/state explains setup failures.
    traci = None  # type: ignore[assignment]
    TRACI_IMPORT_ERROR = f"Cannot import TraCI: {exc}"
else:
    TRACI_IMPORT_ERROR = ""


def _read_network_metadata() -> dict[str, Any]:
    """Read geometry and signal nodes from the SUMO network XML."""
    if not NETWORK_FILE.exists():
        return {
            "label": "SafeCross schematic crossing (network file missing)",
            "traffic_light_count": 0,
            "intersections": [],
            "bounds": {"minX": 0.0, "maxX": 600.0, "minY": -12.6, "maxY": 12.6},
            "edges": [],
            "source_file": NETWORK_FILE.name,
            "source_kind": "schematic",
            "is_real_world": False,
            "osm_linked": False,
            "calibrated": False,
            "coordinate_system": "local SUMO metres; no geographic projection",
            "motorcycle_lane_assumption": True,
            "proposal_safety_limitations": "Simulation-only timing and lane assignment; not a validated or approved field signal plan.",
        }

    root = ET.parse(NETWORK_FILE).getroot()
    edges: list[dict[str, Any]] = []
    all_points: list[tuple[float, float]] = []

    for edge in root.findall("edge"):
        edge_id = edge.get("id", "")
        if edge_id.startswith(":") or edge.get("function") == "internal":
            continue
        drivable_lanes = []
        for lane in edge.findall("lane"):
            allow = set((lane.get("allow") or "").split())
            disallow = set((lane.get("disallow") or "").split())
            # Explicit vehicle-only permissions take precedence; otherwise the
            # lane's default SUMO permissions include road vehicles.
            if allow and allow <= {"pedestrian", "bicycle"}:
                continue
            if {"passenger", "motorcycle", "bus", "taxi", "truck", "delivery"} <= disallow:
                continue
            if lane.get("shape"):
                coords = []
                for token in lane.get("shape", "").split():
                    x_s, y_s = token.split(",", 1)
                    point = (float(x_s), float(y_s))
                    coords.append(point)
                    all_points.append(point)
                if coords:
                    drivable_lanes.append(coords)

        if not drivable_lanes:
            continue

        # The existing edges are straight, with lane shapes having the same
        # number of vertices. Use their mean as a drawable centerline.
        count = min(len(line) for line in drivable_lanes)
        shape = [
            [
                round(sum(line[i][0] for line in drivable_lanes) / len(drivable_lanes), 2),
                round(sum(line[i][1] for line in drivable_lanes) / len(drivable_lanes), 2),
            ]
            for i in range(count)
        ]
        edges.append(
            {
                "id": edge_id,
                "from": edge.get("from"),
                "to": edge.get("to"),
                "shape": shape,
                "lanes": len(drivable_lanes),
            }
        )

    intersections = []
    for junction in root.findall("junction"):
        if junction.get("type") == "traffic_light":
            intersections.append(
                {
                    "id": junction.get("id"),
                    "x": float(junction.get("x", "0")),
                    "y": float(junction.get("y", "0")),
                    "type": "traffic_light",
                    "label": "Schematic mid-block pedestrian crossing",
                }
            )

    if all_points:
        min_x = min(p[0] for p in all_points)
        max_x = max(p[0] for p in all_points)
        min_y = min(p[1] for p in all_points)
        max_y = max(p[1] for p in all_points)
    else:
        min_x, max_x, min_y, max_y = 0.0, 600.0, -12.6, 12.6

    return {
        "label": "600 m schematic arterial with one signalized mid-block crossing",
        "traffic_light_count": len(intersections),
        "intersections": intersections,
        "bounds": {
            "minX": round(min_x, 2),
            "maxX": round(max_x, 2),
            "minY": round(min_y, 2),
            "maxY": round(max_y, 2),
        },
        "edges": edges,
        "source_file": NETWORK_FILE.name,
        "source_kind": "generated schematic SUMO network",
        "is_real_world": False,
        "osm_linked": False,
        "calibrated": False,
        "coordinate_system": "local SUMO metres; no geographic projection",
        "motorcycle_lane_assumption": True,
        "proposal_safety_limitations": "Simulation-only timing and lane assignment; not a validated or approved field signal plan.",
        "lane_assignment": {
            "motorcycle": 1,
            "car_taxi": 2,
            "bus": 3,
            "note": "Runtime-only dedicated-lane assumption; lane 0 is sidewalk.",
        },
    }


NETWORK_METADATA = _read_network_metadata()


def _finite_number(value: Any, name: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number between {low} and {high}")
    number = float(value)
    if not math.isfinite(number) or number < low or number > high:
        raise ValueError(f"{name} must be a number between {low} and {high}")
    return number


def _make_runtime_files(tempdir: Path) -> tuple[Path, Path, Path]:
    """Create isolated inputs and redirect all sensor output to the temp dir."""
    network_tree = ET.parse(NETWORK_FILE)
    for edge in network_tree.getroot().findall("edge"):
        if edge.get("id", "").startswith(":") or edge.get("function") == "internal":
            continue
        for lane in edge.findall("lane"):
            lane_index = lane.get("index")
            if lane_index == "1":
                # Enforce the experiment's synthetic motorcycle-only lane so
                # the motorcycle head start cannot release cars or buses.
                lane.set("allow", "motorcycle")
                lane.attrib.pop("disallow", None)
            elif lane_index in {"2", "3"}:
                allow = lane.get("allow")
                if allow:
                    allowed = [vehicle_class for vehicle_class in allow.split() if vehicle_class != "motorcycle"]
                    if allowed:
                        lane.set("allow", " ".join(allowed))
                    else:
                        lane.attrib.pop("allow", None)
                disallowed = set((lane.get("disallow") or "").split())
                disallowed.add("motorcycle")
                lane.set("disallow", " ".join(sorted(disallowed)))
    network_path = tempdir / "signal_live.net.xml"
    network_tree.write(network_path, encoding="utf-8", xml_declaration=True)

    route_tree = ET.parse(DEMAND_FILE)
    for flow in route_tree.getroot().findall("flow"):
        kind = flow.get("type")
        if kind == "moto":
            flow.set("departLane", "1")
        elif kind in {"car", "taxi"}:
            flow.set("departLane", "2")
        elif kind == "bus":
            flow.set("departLane", "3")
    route_path = tempdir / "demand_live.rou.xml"
    route_tree.write(route_path, encoding="utf-8", xml_declaration=True)

    sensor_tree = ET.parse(SENSOR_FILE)
    for sensor in sensor_tree.getroot().iter():
        if "file" in sensor.attrib:
            filename = Path(sensor.attrib["file"]).name
            sensor.set("file", (tempdir / filename).as_posix())
    sensor_path = tempdir / "sensors_live.add.xml"
    sensor_tree.write(sensor_path, encoding="utf-8", xml_declaration=True)
    return network_path, route_path, sensor_path


class SumoEngine:
    """Serializes access to a single TraCI connection and publishes snapshots."""

    def __init__(self, sumo_binary: str, sim_end: int = SIM_END):
        self.sumo_binary = sumo_binary
        self.sim_end = sim_end
        self.lock = threading.RLock()
        self.condition = threading.Condition(self.lock)
        self.status = "stopped"
        self.scenario = "baseline"
        self.connection = None
        self.worker: threading.Thread | None = None
        self.stop_worker = False
        self.temp_context: tempfile.TemporaryDirectory[str] | None = None
        self.error: str | None = self._configuration_error()
        self.sim_time = 0.0
        self.phase = "STOPPED"
        self.phase_started = 0.0
        self.call_time: float | None = None
        self.last_vehicle_seen = {lane: 0.0 for lane in (
            "loop_EB_1", "loop_EB_2", "loop_EB_3", "loop_WB_1", "loop_WB_2", "loop_WB_3"
        )}
        self.drive_input = {"steer": 0.0, "throttle": 0.0, "brake": 0.0}
        self.ego_insert_requested = False
        self.last_steer_change = 0.0
        self.stopped_vehicles_seen: set[str] = set()
        self.spillback_active = False
        self.spillback_events = 0
        self.max_queue_m = 0.0
        self.snapshot: dict[str, Any] = self._empty_snapshot()

    def _configuration_error(self) -> str | None:
        if not NETWORK_FILE.exists() or not DEMAND_FILE.exists() or not SENSOR_FILE.exists():
            missing = [str(p) for p in (NETWORK_FILE, DEMAND_FILE, SENSOR_FILE) if not p.exists()]
            return "Missing SUMO project inputs: " + ", ".join(missing)
        if traci is None:
            sumo_home = os.environ.get("SUMO_HOME")
            hint = "Install the Python TraCI module in the Python used to run this server."
            if sumo_home:
                hint += " SUMO_HOME is set; ensure its tools folder is on PYTHONPATH."
            return f"{TRACI_IMPORT_ERROR}. {hint}"
        if not shutil.which(self.sumo_binary) and not Path(self.sumo_binary).exists():
            return (
                f"SUMO executable '{self.sumo_binary}' is not on PATH or does not exist. "
                "Set SUMO_BIN to sumo, sumo-gui, or its full executable path."
            )
        return None

    def _empty_snapshot(self) -> dict[str, Any]:
        return {
            "connected": False,
            "running": False,
            "sim_time": 0.0,
            "scenario": self.scenario,
            "vehicles": [],
            "pedestrians": [],
            "signal": {
                "phase": "STOPPED",
                "label": "Simulation stopped",
                "vehicle_state": "red",
                "pedestrian_state": "red",
                "remaining_s": None,
            },
            "metrics": {
                "mean_delay_s": 0.0,
                "p95_delay_s": 0.0,
                "stops": 0,
                "max_queue_m": 0.0,
                "spillback_events": 0,
                "bus_delay_s": 0.0,
                "ped_wait_s": 0.0,
            },
            "network": NETWORK_METADATA,
            "error": self.error,
        }

    def _refresh_config_error(self) -> None:
        self.error = self._configuration_error()
        if self.error:
            self.status = "error"

    def _copy_state(self) -> dict[str, Any]:
        state = dict(self.snapshot)
        state["vehicles"] = list(self.snapshot["vehicles"])
        state["pedestrians"] = list(self.snapshot["pedestrians"])
        state["signal"] = dict(self.snapshot["signal"])
        state["metrics"] = dict(self.snapshot["metrics"])
        state["network"] = dict(NETWORK_METADATA)
        listen_host = getattr(self, "listen_host", None)
        listen_port = getattr(self, "listen_port", None)
        if listen_host and listen_port:
            advertised_host = _local_ipv4() if listen_host in ("0.0.0.0", "::") else listen_host
            base_url = f"http://{advertised_host}:{listen_port}"
            state["network"].update(
                {
                    "listen_host": listen_host,
                    "port": listen_port,
                    "base_url": base_url,
                    "phone_url": f"{base_url}/viewer/controller.html",
                    "phone_accessible": listen_host in ("0.0.0.0", "::"),
                }
            )
        state["scenario"] = self.scenario
        state["connected"] = self.connection is not None
        state["running"] = self.status == "running"
        state["sim_time"] = round(self.sim_time, 1)
        state["error"] = self.error
        state["drive_input"] = dict(self.drive_input)
        state["ego_vehicle_id"] = EGO_ID
        return state

    def get_state(self) -> dict[str, Any]:
        with self.lock:
            return self._copy_state()

    def _build_command(self, tempdir: Path) -> list[str]:
        network_path, route_path, sensor_path = _make_runtime_files(tempdir)
        command = [
            self.sumo_binary,
            "-n", str(network_path),
            "-r", str(route_path),
            "-a", str(sensor_path),
            "--step-length", str(STEP_LENGTH),
            "--end", str(self.sim_end),
            "--seed", "1",
            "--lateral-resolution", "0.8",
            "--collision.check-junctions", "true",
            "--collision.action", "warn",
            "--pedestrian.model", "striping",
            "--no-step-log", "true",
            "--no-warnings", "true",
            "--time-to-teleport", "300",
        ]
        if Path(self.sumo_binary).name.lower().startswith("sumo-gui"):
            command.extend(["--start", "--delay", "0"])
            if GUI_SETTINGS_FILE.exists():
                command.extend(["--gui-settings-file", str(GUI_SETTINGS_FILE)])
        return command

    def _start_locked(self) -> None:
        self._refresh_config_error()
        if self.error:
            raise RuntimeError(self.error)
        if self.status == "running":
            return
        if self.connection is not None and self.status == "paused":
            self.status = "running"
            self.error = None
            self.condition.notify_all()
            return

        self._close_locked()
        self.temp_context = tempfile.TemporaryDirectory(prefix="sumo-live-")
        tempdir = Path(self.temp_context.name)
        command = self._build_command(tempdir)
        label = "safecross-live"
        try:
            traci.start(command, label=label, verbose=False)  # type: ignore[union-attr]
            self.connection = traci.getConnection(label)  # type: ignore[union-attr]
            self.connection.trafficlight.setRedYellowGreenState(TRAFFIC_LIGHT_ID, "GGGGGGr")
            self.connection.vehicle.add(
                EGO_ID,
                "EB",
                typeID="moto",
                departLane="1",
                departPos="0",
                departSpeed="0",
            )
            self.ego_insert_requested = True
        except Exception as exc:
            self._close_locked()
            self.error = f"Could not start SUMO through TraCI: {exc}"
            self.status = "error"
            raise RuntimeError(self.error) from exc

        self.status = "running"
        self.error = None
        self.sim_time = 0.0
        self.phase = "VEH_G"
        self.phase_started = 0.0
        self.call_time = None
        self.last_vehicle_seen = {lane: 0.0 for lane in self.last_vehicle_seen}
        self.stopped_vehicles_seen.clear()
        self.spillback_active = False
        self.spillback_events = 0
        self.max_queue_m = 0.0
        self.snapshot = self._empty_snapshot()
        self._start_worker_locked()

    def _start_worker_locked(self) -> None:
        if self.worker is None or not self.worker.is_alive():
            self.stop_worker = False
            self.worker = threading.Thread(target=self._step_loop, name="sumo-live-step", daemon=True)
            self.worker.start()

    def _close_locked(self) -> None:
        self.status = "stopped"
        if self.connection is not None:
            try:
                self.connection.close(wait=True)
            except Exception:
                pass
            self.connection = None
        if self.temp_context is not None:
            try:
                self.temp_context.cleanup()
            except Exception:
                pass
            self.temp_context = None

    def control(self, action: str, scenario: str | None = None) -> dict[str, Any]:
        with self.lock:
            if action == "scenario":
                if scenario not in SCENARIOS:
                    raise ValueError("scenario must be baseline, proposal, or responsive")
                self._close_locked()
                self.scenario = scenario
                self.error = self._configuration_error()
                self.sim_time = 0.0
                self.phase = "STOPPED"
                self.call_time = None
                self.drive_input = {"steer": 0.0, "throttle": 0.0, "brake": 0.0}
                self.snapshot = self._empty_snapshot()
                return self._copy_state()
            if action == "start":
                self._start_locked()
                return self._copy_state()
            if action == "pause":
                if self.connection is None:
                    raise RuntimeError("Simulation is not connected; start it before pausing")
                if self.status == "running":
                    self.status = "paused"
                return self._copy_state()
            if action == "reset":
                self._close_locked()
                self.error = self._configuration_error()
                self.sim_time = 0.0
                self.phase = "STOPPED"
                self.call_time = None
                self.drive_input = {"steer": 0.0, "throttle": 0.0, "brake": 0.0}
                self.ego_insert_requested = False
                self.stopped_vehicles_seen.clear()
                self.spillback_active = False
                self.spillback_events = 0
                self.max_queue_m = 0.0
                self.snapshot = self._empty_snapshot()
                return self._copy_state()
            raise ValueError("action must be start, pause, reset, or scenario")

    def set_drive(self, values: dict[str, Any]) -> dict[str, Any]:
        normalized = {
            "steer": _finite_number(values.get("steer", 0), "steer", -1.0, 1.0),
            "throttle": _finite_number(values.get("throttle", 0), "throttle", 0.0, 1.0),
            "brake": _finite_number(values.get("brake", 0), "brake", 0.0, 1.0),
        }
        with self.lock:
            self.drive_input = normalized
            return self._copy_state()

    def _step_loop(self) -> None:
        while not self.stop_worker:
            step_started = time.monotonic()
            with self.lock:
                if self.status == "running" and self.connection is not None:
                    try:
                        self.connection.simulationStep()
                        self.sim_time = float(self.connection.simulation.getTime())
                        self._update_controller_locked()
                        self._apply_drive_locked()
                        self.snapshot = self._snapshot_locked()
                        if self.sim_time >= self.sim_end:
                            self.status = "finished"
                            self.snapshot["running"] = False
                    except Exception as exc:
                        self.error = f"SUMO/TraCI step failed: {exc}"
                        self.status = "error"
                        self.snapshot["error"] = self.error
            elapsed = time.monotonic() - step_started
            time.sleep(max(0.005, STEP_LENGTH - elapsed))

    def _waiting_and_crossing(self) -> tuple[list[str], bool, list[str]]:
        assert self.connection is not None
        waiting: list[str] = []
        on_crossing = False
        persons: list[str] = []
        for person_id in self.connection.person.getIDList():
            persons.append(person_id)
            road_id = self.connection.person.getRoadID(person_id)
            if road_id.startswith(":C_c"):
                on_crossing = True
            if road_id in (":C_w0", ":C_w1") and self.connection.person.getWaitingTime(person_id) > 0:
                waiting.append(person_id)
        return waiting, on_crossing, persons

    def _vehicle_gap_locked(self) -> float:
        assert self.connection is not None
        for loop_id in self.last_vehicle_seen:
            if self.connection.inductionloop.getLastStepVehicleNumber(loop_id) > 0:
                self.last_vehicle_seen[loop_id] = self.sim_time
        eb = self.sim_time - max(self.last_vehicle_seen[f"loop_EB_{i}"] for i in (1, 2, 3))
        wb = self.sim_time - max(self.last_vehicle_seen[f"loop_WB_{i}"] for i in (1, 2, 3))
        return min(eb, wb)

    def _set_phase(self, phase: str) -> None:
        self.phase = phase
        self.phase_started = self.sim_time

    def _update_controller_locked(self) -> None:
        assert self.connection is not None
        waiting, on_crossing, _ = self._waiting_and_crossing()
        elapsed = self.sim_time - self.phase_started
        scenario = SCENARIOS[self.scenario]
        policy = scenario["policy"]
        state = "GGGGGGr"

        if self.phase == "VEH_G":
            if policy == "sensor_actuated":
                if waiting and self.call_time is None:
                    self.call_time = self.sim_time
                waited = (self.sim_time - self.call_time) if self.call_time is not None else 0.0
                if self.call_time is not None and elapsed >= 20.0 and (
                    (self._vehicle_gap_locked() >= 2.5 and waiting) or waited >= 30.0
                ):
                    self._set_phase("VEH_Y")
            elif elapsed >= scenario["vehicle_green_s"]:
                self._set_phase("VEH_Y")

        elif self.phase == "VEH_Y" and elapsed >= 3.0:
            self._set_phase("ALL_R")
        elif self.phase == "ALL_R" and elapsed >= 1.0:
            self._set_phase("PED_G")
        elif self.phase == "PED_G" and elapsed >= scenario["walk_s"]:
            self._set_phase("PED_FLASH" if policy == "motorcycle_lead" else "PED_CLR")
        elif self.phase == "PED_CLR":
            # Mirror the existing sensor-actuated clearance rule: extend while
            # a pedestrian is on the crossing, with an 8 s cap.
            if policy == "sensor_actuated" and on_crossing and elapsed < scenario["clearance_s"] + 8.0:
                pass
            elif elapsed >= scenario["clearance_s"]:
                self._set_phase("ALL_R2")
        elif self.phase == "PED_FLASH":
            # Proposal clearance is a real alternating yellow/red signal state
            # in the simulation. Do not release a motorcycle while anyone is
            # still on the crossing, even after the configured 15 s minimum.
            if elapsed >= scenario["clearance_s"] and not on_crossing:
                self._set_phase("ALL_R2")
        elif self.phase == "ALL_R2" and elapsed >= 1.0:
            if policy == "motorcycle_lead":
                self._set_phase("MOTO_HEADSTART")
            else:
                self._set_phase("VEH_G")
                self.call_time = None
        elif self.phase == "MOTO_HEADSTART" and elapsed >= scenario["motorcycle_lead_s"]:
            self._set_phase("VEH_G")

        # Phase output is applied after transitions, so state and phase labels
        # in /api/state describe the exact live TraCI state.
        if self.phase == "VEH_G":
            state = "GGGGGGr"
        elif self.phase == "VEH_Y":
            state = "yyyyyyr"
        elif self.phase in ("ALL_R", "PED_CLR", "ALL_R2"):
            state = "rrrrrrr"
        elif self.phase == "PED_G":
            state = "rrrrrrG"
        elif self.phase == "PED_FLASH":
            flash_on = int((self.sim_time - self.phase_started) / STEP_LENGTH) % 2 == 0
            state = "rrrrrry" if flash_on else "rrrrrrr"
        elif self.phase == "MOTO_HEADSTART":
            # Link indices 0 and 3 are lane 1 in the two travel directions.
            state = "GrrGrrr"
        self.connection.trafficlight.setRedYellowGreenState(TRAFFIC_LIGHT_ID, state)

    def _apply_drive_locked(self) -> None:
        assert self.connection is not None
        if EGO_ID not in self.connection.vehicle.getIDList():
            return
        throttle = self.drive_input["throttle"]
        brake = self.drive_input["brake"]
        if throttle > 0 or brake > 0:
            acceleration = throttle * 3.0 - brake * 6.0
            self.connection.vehicle.setAcceleration(EGO_ID, acceleration, STEP_LENGTH)
        else:
            self.connection.vehicle.setSpeed(EGO_ID, -1)

        # Steering maps to continuous lateral lane position, constrained to
        # lane 1 (the simulation's dedicated motorcycle lane). SUMO retains
        # car-following, braking, collision, and red-light safety checks.
        steer = self.drive_input["steer"]
        if abs(steer) > 0.02:
            try:
                lane_id = self.connection.vehicle.getLaneID(EGO_ID)
                lane_index = int(lane_id.rsplit("_", 1)[1])
                if lane_index == 1:
                    lateral = max(-0.4, min(0.4, steer * 0.4))
                    self.connection.vehicle.setLateralLanePosition(EGO_ID, lateral)
            except Exception:
                # A junction transition can briefly expose an internal lane;
                # steering resumes on the next ordinary road lane.
                pass

    def _queue_metrics_locked(self, vehicle_ids: list[str]) -> tuple[float, bool, int]:
        assert self.connection is not None
        queue_by_edge: dict[str, list[float]] = {"DC": [], "EC": []}
        stops = 0
        for vehicle_id in vehicle_ids:
            speed = float(self.connection.vehicle.getSpeed(vehicle_id))
            if speed < 0.1:
                stops += 1
                self.stopped_vehicles_seen.add(vehicle_id)
            lane_id = self.connection.vehicle.getLaneID(vehicle_id)
            if lane_id.startswith("DC_") or lane_id.startswith("EC_"):
                edge_id = lane_id.split("_", 1)[0]
                lane_pos = float(self.connection.vehicle.getLanePosition(vehicle_id))
                lane_len = float(self.connection.lane.getLength(lane_id))
                distance_to_signal = lane_len - lane_pos
                if speed < 0.1 and distance_to_signal <= 100.0:
                    queue_by_edge[edge_id].append(max(0.0, distance_to_signal))
        current_max = max((max(values) + 4.6 for values in queue_by_edge.values() if values), default=0.0)
        self.max_queue_m = max(self.max_queue_m, current_max)
        spillback = current_max >= 50.0
        if spillback and not self.spillback_active:
            self.spillback_events += 1
        self.spillback_active = spillback
        return current_max, spillback, stops

    @staticmethod
    def _percentile95(values: list[float]) -> float:
        if not values:
            return 0.0
        values.sort()
        return values[min(len(values) - 1, math.ceil(0.95 * len(values)) - 1)]

    def _signal_snapshot_locked(self) -> dict[str, Any]:
        assert self.connection is not None
        raw = self.connection.trafficlight.getRedYellowGreenState(TRAFFIC_LIGHT_ID)
        elapsed = max(0.0, self.sim_time - self.phase_started)
        policy = SCENARIOS[self.scenario]["policy"]
        remaining: float | None = None
        if self.phase == "VEH_G":
            if policy == "sensor_actuated":
                remaining = None
            else:
                remaining = max(0.0, SCENARIOS[self.scenario]["vehicle_green_s"] - elapsed)
        elif self.phase == "VEH_Y":
            remaining = max(0.0, 3.0 - elapsed)
        elif self.phase in ("ALL_R", "ALL_R2"):
            remaining = max(0.0, 1.0 - elapsed)
        elif self.phase == "PED_G":
            remaining = max(0.0, SCENARIOS[self.scenario]["walk_s"] - elapsed)
        elif self.phase == "PED_CLR":
            remaining = max(0.0, SCENARIOS[self.scenario]["clearance_s"] - elapsed)
        elif self.phase == "PED_FLASH":
            remaining = max(0.0, SCENARIOS[self.scenario]["clearance_s"] - elapsed)
        elif self.phase == "MOTO_HEADSTART":
            remaining = max(0.0, SCENARIOS[self.scenario]["motorcycle_lead_s"] - elapsed)

        if self.phase == "VEH_G":
            label, vehicle_state, pedestrian_state = "Vehicles green", "green", "red"
        elif self.phase == "VEH_Y":
            label, vehicle_state, pedestrian_state = "Vehicle clearance", "yellow", "red"
        elif self.phase == "PED_G":
            label, vehicle_state, pedestrian_state = "Pedestrian walk", "red", "walk"
        elif self.phase == "PED_CLR":
            label, vehicle_state, pedestrian_state = "Pedestrian clearance", "red", "red"
        elif self.phase == "PED_FLASH":
            label, vehicle_state, pedestrian_state = "Pedestrian flashing clearance", "red", "flashing"
        elif self.phase == "MOTO_HEADSTART":
            label, vehicle_state, pedestrian_state = "Motorcycle head start", "motorcycles green; other vehicles red", "red"
        elif self.phase in ("ALL_R", "ALL_R2"):
            label, vehicle_state, pedestrian_state = "All-red clearance", "red", "red"
        else:
            label, vehicle_state, pedestrian_state = self.phase, "red", "red"
        return {
            "phase": self.phase,
            "label": label,
            "vehicle_state": vehicle_state,
            "pedestrian_state": pedestrian_state,
            "remaining_s": round(remaining, 1) if remaining is not None else None,
            "raw_state": raw,
        }

    def _snapshot_locked(self) -> dict[str, Any]:
        assert self.connection is not None
        vehicle_ids = list(self.connection.vehicle.getIDList())
        persons = list(self.connection.person.getIDList())
        vehicles = []
        delay_values: list[float] = []
        bus_delay_values: list[float] = []
        for vehicle_id in vehicle_ids:
            x, y = self.connection.vehicle.getPosition(vehicle_id)
            vehicle_type = self.connection.vehicle.getTypeID(vehicle_id)
            speed = float(self.connection.vehicle.getSpeed(vehicle_id))
            loss = float(self.connection.vehicle.getTimeLoss(vehicle_id))
            delay_values.append(loss)
            if vehicle_type == "bus":
                bus_delay_values.append(loss)
            vehicles.append(
                {
                    "id": vehicle_id,
                    "type": vehicle_type,
                    "x": round(float(x), 2),
                    "y": round(float(y), 2),
                    "angle": round(float(self.connection.vehicle.getAngle(vehicle_id)), 1),
                    "speed": round(speed, 2),
                }
            )

        pedestrian_states = []
        waiting_times = []
        for person_id in persons:
            x, y = self.connection.person.getPosition(person_id)
            road_id = self.connection.person.getRoadID(person_id)
            wait = float(self.connection.person.getWaitingTime(person_id))
            waiting = road_id in (":C_w0", ":C_w1") and wait > 0.0
            if waiting:
                waiting_times.append(wait)
            pedestrian_states.append(
                {
                    "id": person_id,
                    "x": round(float(x), 2),
                    "y": round(float(y), 2),
                    "waiting": waiting,
                    # No pedestrian rule-violation classifier is currently
                    # implemented, so avoid presenting an invented false result.
                    "violating": None,
                }
            )

        queue_m, _, stops = self._queue_metrics_locked(vehicle_ids)
        return {
            "connected": True,
            "running": self.status == "running",
            "sim_time": round(self.sim_time, 1),
            "scenario": self.scenario,
            "vehicles": vehicles,
            "pedestrians": pedestrian_states,
            "signal": self._signal_snapshot_locked(),
            "metrics": {
                "mean_delay_s": round(sum(delay_values) / len(delay_values), 1) if delay_values else 0.0,
                "p95_delay_s": round(self._percentile95(delay_values), 1),
                "stops": stops,
                "max_queue_m": round(queue_m, 1),
                "spillback_events": self.spillback_events,
                "bus_delay_s": round(sum(bus_delay_values) / len(bus_delay_values), 1) if bus_delay_values else 0.0,
                "ped_wait_s": round(sum(waiting_times) / len(waiting_times), 1) if waiting_times else 0.0,
            },
            "network": NETWORK_METADATA,
            "error": self.error,
            "drive_input": dict(self.drive_input),
            "ego_vehicle_id": EGO_ID,
        }


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "SafeCrossSUMO/0.1"

    @property
    def engine(self) -> SumoEngine:
        return self.server.engine  # type: ignore[attr-defined]

    def _headers(self, status: int, body: bytes, content_type: str = "application/json; charset=utf-8") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict[str, Any]) -> None:
        self._headers(status, json.dumps(payload, separators=(",", ":")).encode("utf-8"))

    def _read_json(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Invalid Content-Length") from exc
        if length <= 0 or length > MAX_BODY_BYTES:
            raise ValueError(f"JSON body must be between 1 and {MAX_BODY_BYTES} bytes")
        try:
            value = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Body must be valid UTF-8 JSON") from exc
        if not isinstance(value, dict):
            raise ValueError("JSON body must be an object")
        return value

    def do_OPTIONS(self) -> None:  # noqa: N802
        self._headers(204, b"")

    def do_GET(self) -> None:  # noqa: N802
        request_path = urlsplit(self.path).path
        if request_path.rstrip("/") == "/api/state":
            self._json(200, self.engine.get_state())
            return
        if request_path.rstrip("/") == "/api/health":
            state = self.engine.get_state()
            self._json(200, {"ok": state["error"] is None, "connected": state["connected"], "error": state["error"]})
            return
        if request_path == "/":
            self.send_response(302)
            self.send_header("Location", "/viewer/controller.html")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if request_path.startswith("/viewer/"):
            self._serve_viewer_file(request_path)
            return
        self._json(404, {"error": "Not found", "routes": ["GET /api/state", "GET /api/health", "POST /api/control", "POST /api/drive"]})

    def _serve_viewer_file(self, request_path: str) -> None:
        """Serve only files inside the project viewer directory for phone access."""
        relative = unquote(request_path[len("/viewer/"):])
        candidate = (VIEWER_DIR / relative).resolve()
        try:
            candidate.relative_to(VIEWER_DIR.resolve())
        except ValueError:
            self._json(403, {"error": "Path is outside the viewer directory"})
            return
        if not candidate.is_file():
            self._json(404, {"error": f"Viewer file not found: /viewer/{relative}"})
            return
        try:
            body = candidate.read_bytes()
        except OSError as exc:
            self._json(500, {"error": f"Could not read viewer file: {exc}"})
            return
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in ("application/javascript", "application/json", "image/svg+xml"):
            content_type += "; charset=utf-8"
        self._headers(200, body, content_type)

    def do_POST(self) -> None:  # noqa: N802
        if self.path.rstrip("/") not in ("/api/control", "/api/drive"):
            self._json(404, {"error": "Not found"})
            return
        try:
            payload = self._read_json()
            if self.path.rstrip("/") == "/api/drive":
                state = self.engine.set_drive(payload)
            else:
                action = payload.get("action")
                scenario = payload.get("scenario")
                if not isinstance(action, str):
                    raise ValueError("action must be a string")
                if scenario is not None and not isinstance(scenario, str):
                    raise ValueError("scenario must be a string")
                state = self.engine.control(action, scenario)
            self._json(200, {"ok": True, "state": state})
        except ValueError as exc:
            self._json(400, {"ok": False, "error": str(exc), "state": self.engine.get_state()})
        except RuntimeError as exc:
            code = 503 if "not configured" in str(exc).lower() or "cannot import" in str(exc).lower() or "sumo executable" in str(exc).lower() else 409
            self._json(code, {"ok": False, "error": str(exc), "state": self.engine.get_state()})
        except Exception as exc:
            self._json(500, {"ok": False, "error": f"API error: {exc}", "state": self.engine.get_state()})

    def log_message(self, fmt: str, *args: Any) -> None:
        # Keep request logs concise; SUMO status is available through /api/state.
        sys.stderr.write("[live-api] " + fmt % args + "\n")


class SafeCrossHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], engine: SumoEngine):
        self.engine = engine
        self.engine.listen_host = address[0]
        self.engine.listen_port = address[1]
        super().__init__(address, ApiHandler)


def _local_ipv4() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 80))
            return str(sock.getsockname()[0])
    except OSError:
        return "<computer-local-ip>"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the SafeCross local SUMO live API")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address; 0.0.0.0 allows a phone on the same Wi-Fi")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--end", type=int, default=SIM_END, help="Simulation end time in SUMO seconds")
    parser.add_argument("--sumo-bin", default=os.environ.get("SUMO_BIN", "sumo"), help="sumo, sumo-gui, or executable path")
    args = parser.parse_args()

    engine = SumoEngine(args.sumo_bin, args.end)
    server = SafeCrossHTTPServer((args.host, args.port), engine)
    print(f"SafeCross SUMO API listening at http://{args.host}:{args.port}")
    print(f"Health: http://127.0.0.1:{args.port}/api/health")
    if args.host in ("0.0.0.0", "::"):
        print(f"Same-Wi-Fi phone URL: http://{_local_ipv4()}:{args.port}/viewer/controller.html")
        print("This development server has no authentication; use only on a trusted local network.")
    if engine.error:
        print(f"SUMO setup issue: {engine.error}", file=sys.stderr)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        print("\nStopping SafeCross SUMO API...")
    finally:
        with engine.lock:
            engine.stop_worker = True
            engine._close_locked()
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()

"""An area = a folder with a street, its traffic and an area.json that says what is where.

    area.json
      name, title, place, country, lefthand, speed_limit_kmh
      net               street file (.net.xml)
      additional        vehicle types + signal programmes (plans.add.xml)
      junctions         [[signal id, name], ...]  the junctions we grade
      periods           {period: {label, clock, routes: [...]}}
      drive_routes      {key: {label, from, to}}  routes you can drive yourself (optional)
      roadworks         [{name, label, lanes: [lane ids closed to traffic]}]  (optional)

Phaya Thai Road (this folder) is the default area. Imported areas live in world/areas/<name>/.
"""
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))

class Area:
    def __init__(self, folder=None):
        self.folder = os.path.abspath(folder or HERE)
        with open(os.path.join(self.folder, "area.json"), encoding="utf-8") as f: self.meta = A = json.load(f)
        self.name, self.title = A["name"], A.get("title", A["name"])
        self.net = os.path.join(self.folder, A["net"])
        self.additional = [os.path.join(self.folder, f) for f in A["additional"]]
        self.junctions = [tuple(j) for j in A["junctions"]]
        self.periods = A["periods"]
        self.speed_limit = A.get("speed_limit_kmh", 50) / 3.6
        self.drive_routes = A.get("drive_routes", {})
        self.roadworks = {r["name"]: r for r in A.get("roadworks", [])}

    def routes(self, period):
        return [os.path.join(self.folder, f) for f in self.periods[period]["routes"]]

    def close_lanes(self, conn, roadworks):
        """Road works: shut the listed lanes to all traffic (cars merge into the open lanes). Returns the closed lane ids."""
        if not roadworks: return []
        lanes = self.roadworks[roadworks]["lanes"]
        for ln in lanes: conn.lane.setAllowed(ln, ["authority"])      # only works vehicles may use it
        return lanes

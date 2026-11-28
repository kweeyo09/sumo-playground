// Builds a repeatable two-hour SUMO demand profile from the BMA workbook
// summary and the new OSM network.  It deliberately records route splits and
// motorcycle demand as assumptions in the generated XML comments.
const fs = require("node:fs");
const path = require("node:path");

const here = __dirname;
const networkPath = path.resolve(process.argv[2] || path.join(here, "../osm/phaya_thai_new.net.xml"));
const sourcePath = path.join(here, "bma_mhorleng_source.json");
const outputPath = path.resolve(process.argv[3] || path.join(here, "bma_mhorleng_oct27_am.rou.xml"));
const minApproachMeters = 300;
const simulationSeconds = 7200;
const source = JSON.parse(fs.readFileSync(sourcePath, "utf8"));
const networkXml = fs.readFileSync(networkPath, "utf8");

function attrs(raw) {
  const result = {};
  for (const match of raw.matchAll(/([\w:-]+)="([^"]*)"/g)) result[match[1]] = match[2];
  return result;
}

const edges = new Map();
for (const match of networkXml.matchAll(/<edge\b([^>]*)>([\s\S]*?)<\/edge>/g)) {
  const a = attrs(match[1]);
  if (!a.id || a.id.startsWith(":")) continue;
  const lanes = [...match[2].matchAll(/<lane\b([^>]*)\/>/g)].map(m => attrs(m[1]));
  const laneLength = Number(lanes[0]?.length || 0);
  const motorAccess = lanes.some(lane => {
    const allow = (lane.allow || "").split(/\s+/).filter(Boolean);
    const disallow = (lane.disallow || "").split(/\s+/).filter(Boolean);
    return allow.length ? allow.some(v => ["passenger", "motorcycle", "bus", "truck"].includes(v))
      : !["passenger", "motorcycle", "bus", "truck"].every(v => disallow.includes(v));
  });
  if (laneLength > 0 && motorAccess) edges.set(a.id, { length: laneLength, from: a.from, to: a.to });
}

const predecessors = new Map();
for (const match of networkXml.matchAll(/<connection\b([^>]*)\/>/g)) {
  const a = attrs(match[1]);
  if (!edges.has(a.from) || !edges.has(a.to)) continue;
  if (!predecessors.has(a.to)) predecessors.set(a.to, new Set());
  predecessors.get(a.to).add(a.from);
}

function upstreamPath(target) {
  if (!edges.has(target)) throw new Error(`Network edge not found: ${target}`);
  const queue = [{ back: [target], distance: edges.get(target).length }];
  let expansions = 0;
  while (queue.length && expansions < 100000) {
    const state = queue.pop();
    if (state.distance >= minApproachMeters) return state.back;
    expansions++;
    const candidates = [...(predecessors.get(state.back[0]) || [])]
      .filter(id => !state.back.includes(id))
      .sort((a, b) => edges.get(a).length - edges.get(b).length);
    for (const id of candidates) {
      queue.push({ back: [id, ...state.back], distance: state.distance + edges.get(id).length });
    }
  }
  throw new Error(`Could not find ${minApproachMeters}m of connected approach before ${target}`);
}

// Four connected movements terminating at four separate OSM-mapped
// signalized crossings. They are not approaches to one shared intersection.
const movementPairs = [
  ["481010902#1", "481010902#2"],
  ["185059751#0", "185059751#1"],
  ["157800015#1", "157800015#2"],
  ["309100306#0", "309100306#1"],
];
const routes = movementPairs.map(([incoming, outgoing], i) => {
  const approach = upstreamPath(incoming);
  if (!edges.has(outgoing)) throw new Error(`Network edge not found: ${outgoing}`);
  return { id: `move_${i + 1}`, edges: [...approach, outgoing] };
});

const reported = source.observed_totals_over_two_hours;
const classifiedTotal = Object.entries(reported).filter(([k]) => k !== "all_reported_vehicles").reduce((sum, [, v]) => sum + Number(v), 0);
const assumedMotorcycles = classifiedTotal * (0.4 / 0.6); // existing prototype assumption, not observed BMA data
const classCounts = [
  ["car", "car", Number(reported.passenger_cars)],
  ["van_pickup", "van_pickup", Number(reported.vans_pickups)],
  ["bus", "bus", Number(reported.large_buses)],
  ["truck", "truck", Number(reported.trucks)],
  ["three_wheeler", "three_wheeler", Number(reported.three_wheelers)],
  ["motorcycle", "motorcycle", assumedMotorcycles],
].filter(([, , count]) => count > 0);

const xml = [];
xml.push(`<?xml version="1.0" encoding="UTF-8"?>`);
xml.push(`<!-- BMA historical demand: ${source.observed_site}, ${source.period}; ${source.source_file}.`);
xml.push(`     Observed class counts are divided evenly across four through movements (assumption).`);
xml.push(`     The routes terminate at four separate OSM signalized crossings, not one junction.`);
xml.push(`     Motorcycle share 40% is imputed from the prototype; there are no pedestrian counts.`);
xml.push(`     Per-second Bernoulli flow probabilities create seed-dependent arrivals over ${simulationSeconds}s. -->`);
xml.push(`<routes>`);
xml.push(`  <vType id="car" vClass="passenger" accel="2.6" decel="4.5" length="4.6" width="1.8" maxSpeed="16.7" sigma="0.5"/>`);
xml.push(`  <vType id="van_pickup" vClass="passenger" accel="2.2" decel="4.5" length="5.2" width="2.0" maxSpeed="16.7" sigma="0.5"/>`);
xml.push(`  <vType id="bus" vClass="bus" accel="1.2" decel="4.0" length="11.5" width="2.5" maxSpeed="13.9" sigma="0.5"/>`);
xml.push(`  <vType id="truck" vClass="truck" accel="1.1" decel="4.0" length="8.0" width="2.4" maxSpeed="13.9" sigma="0.5"/>`);
xml.push(`  <vType id="three_wheeler" vClass="passenger" accel="1.8" decel="4.2" length="3.0" width="1.3" maxSpeed="13.9" sigma="0.7"/>`);
xml.push(`  <vType id="motorcycle" vClass="motorcycle" accel="2.8" decel="4.8" length="2.2" width="0.8" maxSpeed="16.7" sigma="0.6"/>`);
for (const route of routes) xml.push(`  <route id="${route.id}" edges="${route.edges.join(" ")}"/>`);
for (const [type, , count] of classCounts) {
  const probability = (count / movementPairs.length / simulationSeconds).toFixed(8);
  for (const route of routes) xml.push(`  <flow id="${type}_${route.id}" type="${type}" route="${route.id}" begin="0" end="${simulationSeconds}" probability="${probability}" departLane="best" departSpeed="max"/>`);
}
xml.push(`</routes>`, "");
fs.writeFileSync(outputPath, xml.join("\n"));
console.log(JSON.stringify({
  network: networkPath,
  source: source.source_file,
  output: outputPath,
  movements: routes.map(route => ({ id: route.id, edges: route.edges, modeledLength_m: Number(route.edges.reduce((sum, id) => sum + edges.get(id).length, 0).toFixed(1)) })),
  probabilities_per_1s_step: Object.fromEntries(classCounts.map(([type, , count]) => [type, Number((count / movementPairs.length / simulationSeconds).toFixed(8))])),
  observedVehicles_2h: classifiedTotal,
  imputedMotorcycles_2h: Math.round(assumedMotorcycles),
}, null, 2));

(() => {
  const API = "";
  const $ = (id) => document.getElementById(id);
  const els = {
    status: $("engine-status"), session: $("session-label"), hint: $("control-hint"), start: $("start-button"), pause: $("pause-button"), reset: $("reset-button"),
    time: $("sim-time"), map: $("network-map"), road: $("road-layer"), nodes: $("junction-layer"), signals: $("signal-layer"), agents: $("agent-layer"), overlay: $("map-overlay"),
    site: $("site-name"), siteNote: $("site-note"), mapTag: $("map-tag"), mapCoordinate: $("map-coordinate"), source: $("network-source"), count: $("agent-count"), phasePill: $("phase-pill"), phase: $("phase-label"), phaseDetail: $("phase-detail"),
    pedCalls: $("ped-call-count"), pedCount: $("ped-wait-count"), pedWait: $("ped-wait-time"),
  };
  const scenarios = { baseline: "SUMO fixed-time baseline", responsive: "Demand-responsive", ai_optimized: "AI-optimized" };
  const localReference = {
    id: "bma_mhorleng_2026-10-27_am",
    source: "BMA Traffic volume data/Oct2026.xlsx",
    source_url: "https://traffic.bangkok.go.th/re_intersection/intersection/intersection.html",
    site: "Mhorleng intersection",
    date: "27 October 2026",
    period: "07:00–09:00",
    observed_total: 9653,
    classes: { passenger_cars: 7338, vans_pickups: 2016, large_buses: 148, trucks: 86, three_wheelers: 65 },
    motorcycles_imputed: 6435,
    site_match: false,
    note: "Proxy demand only; count site is about 880 m from the nearest modeled vehicle signal."
  };
  const colors = { red: "red", amber: "amber", green: "green", f: "red", r: "red", y: "amber", g: "green" };
  let connected = false, lastState = null, lastPollAt = 0, selectedScenario = "baseline", showReference = true, dragTarget = null;
  let cachedNetwork = null;
  let cachedStaticMap = { key: null, project: null, signalPositions: [], schematicSignal: null };
  let lastSignalMapKey = null, lastAgentMapKey = null;

  const fmtTime = (seconds) => {
    const t = Math.max(0, Math.floor(Number(seconds) || 0));
    return `${String(Math.floor(t / 60)).padStart(2,"0")}:${String(t % 60).padStart(2,"0")}`;
  };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const numeric = (v, unit="", digits=1) => v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v)) ? `${Number(v).toFixed(digits)}${unit}` : "—";
  const count = (v) => v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v)) ? Math.round(Number(v)).toLocaleString() : "—";

  function setOffline(error) {
    connected = false;
    els.status.classList.remove("connected");
    els.status.innerHTML = "<i></i><b>ENGINE OFFLINE</b>";
    els.session.textContent = "NOT CONNECTED";
    els.hint.textContent = error || "Start the local bridge to connect this screen to TraCI.";
    els.start.disabled = false;
    els.pause.disabled = true;
    els.reset.disabled = true;
    $("seed-input").disabled = true;
    els.overlay.classList.remove("hidden");
    $("map-coordinate").textContent = "TraCI feed not connected";
  }

  function setOnline(state) {
    if (state.network) cachedNetwork = state.network;
    else if (cachedNetwork) state.network = cachedNetwork;
    connected = !!state.connected;
    els.status.classList.toggle("connected", connected);
    els.status.innerHTML = connected ? "<i></i><b>TRACI CONNECTED</b>" : "<i></i><b>ENGINE OFFLINE</b>";
    els.session.textContent = state.running ? "RUNNING" : connected ? "PAUSED" : "NOT CONNECTED";
    els.hint.textContent = state.error || (connected ? "SUMO is the source of live vehicle, pedestrian and signal state." : "Start the local bridge to connect this screen to TraCI.");
    els.start.disabled = !!state.running;
    els.pause.disabled = !connected;
    $("seed-input").disabled = !connected;
    els.pause.innerHTML = state.running ? "Ⅱ <span>Pause</span>" : "▶ <span>Resume</span>";
    els.reset.disabled = !connected;
    els.overlay.classList.toggle("hidden", connected);
    els.time.textContent = fmtTime(state.sim_time);
    els.site.textContent = state.network?.label || "Phaya Thai Road crossing";
    els.siteNote.textContent = state.network?.description || "OSM-derived corridor · SUMO signal plans";
    $("truth-label").textContent = state.network?.kind === "osm"
      ? "OSM-derived corridor geometry · demand and signal timings need local calibration."
      : "Schematic geometry and demand are model assumptions until calibrated.";
    const tlsCount = state.network?.traffic_light_count;
    const corridorCount = state.network?.corridor_junction_count || state.network?.corridor_intersections?.length;
    els.mapTag.textContent = corridorCount ? `OSM CORRIDOR · ${corridorCount} JUNCTIONS` : state.network?.kind === "osm" ? `OSM NETWORK · ${tlsCount ?? "?"} SIGNAL${tlsCount === 1 ? "" : "S"}` : "SCHEMATIC · 600 M";
    els.source.textContent = state.network?.source || "Local SUMO network";
    els.count.textContent = String((state.vehicles?.length || 0) + (state.pedestrians?.length || 0));
    const interval = lastPollAt ? ((performance.now() - lastPollAt) / 1000).toFixed(2) : "—";
    lastPollAt = performance.now();
    $("step-rate").textContent = interval === "—" ? "—" : `${interval} s poll`;
    $("map-coordinate").textContent = state.network?.bounds ? `X ${Number(state.network.bounds.minX).toFixed(0)}–${Number(state.network.bounds.maxX).toFixed(0)} · Y ${Number(state.network.bounds.minY).toFixed(0)}–${Number(state.network.bounds.maxY).toFixed(0)}` : "SUMO model coordinates";
    drawNetwork(state.network, state.vehicles || [], state.pedestrians || [], state.phone_vehicle_id, state.signal || {});
    updateSignal(state.signal || {});
    updateKpis(state.metrics || {});
    updateComparison(state.results || {});
    updateReference(state.data_provenance || {}, state.metrics || {}, state.sim_time);
    updateScenarioAvailability(state.scenarios || {});
    for (const id of Object.keys(scenarios)) {
      const choice = document.querySelector(`[data-scenario="${id}"]`);
      if (choice) choice.classList.toggle("selected", (state.scenario || selectedScenario) === id);
    }
  }

  function updateSignal(signal) {
    const p = String(signal.phase || signal.pedestrian_state || "offline").toLowerCase();
    const veh = String(signal.vehicle_state || "r").toLowerCase();
    const ped = String(signal.pedestrian_state || "r").toLowerCase();
    const set = (id, on) => $(id).classList.toggle("on", !!on);
    set("vehicle-red", veh.includes("r")); set("vehicle-amber", veh.includes("y")); set("vehicle-green", veh.includes("g"));
    set("ped-red", ped.includes("r") || ped.includes("f") && Math.floor((lastState?.sim_time || 0) * 2) % 2 === 0); set("ped-green", ped.includes("g"));
    const active = !!signal.phase;
    els.phasePill.classList.toggle("active", active);
    els.phasePill.textContent = active ? p.replaceAll("_", " ").toUpperCase() : "OFFLINE";
    els.phase.textContent = signal.label || (active ? p.replaceAll("_", " ") : "No active phase");
    els.phaseDetail.textContent = signal.remaining_s != null && Number.isFinite(Number(signal.remaining_s)) ? `${numeric(signal.remaining_s)} s to phase change` : "Live controller telemetry";
    els.pedCalls.textContent = signal.ped_calls ?? "—";
    els.pedCount.textContent = signal.ped_waiting ?? lastState?.metrics?.ped_waiting ?? "—";
    els.pedWait.textContent = numeric(lastState?.metrics?.ped_wait_s, " s");
  }

  function updateKpis(m) {
    $("kpi-delay").innerHTML = `${numeric(m.mean_delay_s)}<small> sec avg</small>`;
    $("kpi-p95").innerHTML = `${numeric(m.p95_delay_s)}<small> sec</small>`;
    $("kpi-stops").textContent = count(m.stops);
    $("kpi-queue").innerHTML = `${numeric(m.max_queue_m)}<small> m</small>`;
    $("kpi-spillback").textContent = count(m.spillback_events);
    $("kpi-ped").innerHTML = `${numeric(m.ped_wait_s)}<small> sec avg</small>`;
    $("kpi-bus").innerHTML = `${numeric(m.bus_delay_s)}<small> sec avg</small>`;
    $("kpi-queue-delta").textContent = m.queue_measurement_note || "Longest observed queue on monitored signal approaches";
    $("kpi-bus-delta").textContent = m.bus_trips == null ? "No bus delay until a bus is observed" : `${count(m.bus_trips)} modeled buses observed`;
    $("kpi-ped-delta").textContent = m.ped_wait_s == null ? (m.pedestrian_note || "Unavailable · this run has no pedestrian agents") : `p95 ${numeric(m.ped_p95_wait_s)} s · ${count(m.ped_waiting)} waiting`;
  }

  function updateScenarioAvailability(support) {
    for (const id of Object.keys(scenarios)) {
      const choice = document.querySelector(`[data-scenario="${id}"]`);
      if (!choice) continue;
      const state = support[id] || {};
      const supported = state.supported;
      choice.disabled = supported === false || supported == null;
      choice.setAttribute("aria-disabled", String(choice.disabled));
      const status = choice.querySelector(".policy-state");
      status.textContent = supported === true ? "READY" : supported === false ? "NOT READY" : "CHECKING";
      status.classList.toggle("pending", supported !== true);
      if (id === "ai_optimized") {
        $("policy-note").textContent = supported === false
          ? (state.reason || "The backend has not produced an AI-optimized plan yet.")
          : "Matched comparisons use the same demand and seed. AI is an offline plan candidate; SUMO remains the evaluator.";
        if (supported === false) status.textContent = "NOT AVAILABLE";
      }
    }
    const proposal = support.proposal || {};
    const note = $("proposal-note");
    const state = $("proposal-state");
    const supported = proposal.supported;
    note.classList.toggle("unsupported", supported === false);
    state.textContent = supported === false
      ? (proposal.reason || "Not modeled: needs separate pedestrian clearance and motorcycle signal groups.")
      : supported === true ? "Available as a separate experimental policy."
      : "Not evaluated in this network yet.";
  }

  function updateReference(provenance, metrics={}, simTime=0) {
    const results = $("reference-results");
    const supplied = provenance.reference_profile || provenance.reference;
    const ref = supplied && supplied.observed_total != null ? supplied : localReference;
    results.hidden = !showReference;
    $("reference-visible").checked = showReference;
    if (!showReference) return;
    $("reference-total").textContent = count(ref.observed_total);
    const classes = ref.classes || {};
    $("reference-cars").textContent = count(classes.passenger_cars);
    $("reference-vans").textContent = count(classes.vans_pickups);
    $("reference-buses").textContent = count(classes.large_buses);
    const otherCount = classes.trucks == null || classes.three_wheelers == null ? null : Number(classes.trucks) + Number(classes.three_wheelers);
    $("reference-other").textContent = count(otherCount);
    const imputed = ref.motorcycles_imputed;
    document.querySelector(".reference-breakdown .imputed b").textContent = imputed == null ? "Not reported" : count(imputed);
    document.querySelector(".reference-breakdown .imputed small").textContent = imputed == null ? "Motorcycles · no count" : "Motorcycles · imputed";
    const isLocalReference = ref === localReference;
    const referenceMeta = [ref.site, ref.date, ref.period].filter(Boolean).join(" · ");
    $("reference-description").textContent = referenceMeta || (isLocalReference ? "Historical BMA count profile" : "Profile details not supplied");
    $("reference-source-label").textContent = `Source: ${ref.source || (isLocalReference ? localReference.source : "Not supplied")}`;
    const sourceUrl = safeHttpsUrl(ref.source_url);
    const sourceLink = $("reference-source-link");
    sourceLink.href = sourceUrl || "#";
    sourceLink.hidden = !sourceUrl;
    $("reference-match").textContent = ref.site_match === true ? "MATCHED SITE" : (ref.note || (isLocalReference ? localReference.note : "Site match not confirmed."));
    $("reference-match").classList.toggle("matched", ref.site_match === true);
    $("reference-match").classList.toggle("caution", ref.site_match !== true);
    const departed = metrics.vehicles_departed;
    const completed = metrics.completed_trips;
    const active = metrics.vehicles_in_network;
    $("model-departed").textContent = count(departed);
    $("model-completed").textContent = count(completed);
    $("model-active").textContent = count(active);
    $("model-window").textContent = `Current SUMO run · ${fmtTime(simTime)} simulated`;
    $("reference-caveat").textContent = `Observed profile: ${ref.period || "two-hour count"} at ${ref.site || "a nearby site"}. SUMO values cover this run only (${fmtTime(simTime)} simulated). Match the site, demand and time window before comparing volumes; this is not a calibrated delay comparison.`;
    updatePublicAlternatives(provenance.public_alternatives);
  }

  function safeHttpsUrl(value) {
    try { const url = new URL(value); return url.protocol === "https:" ? url.href : ""; }
    catch { return ""; }
  }

  function updatePublicAlternatives(items) {
    if (!Array.isArray(items) || !items.length) return;
    const container = $("reference-public-links");
    const links = items.filter(item => item && safeHttpsUrl(item.url));
    if (!links.length) return;
    container.replaceChildren();
    for (const item of links) {
      const anchor = document.createElement("a");
      anchor.href = safeHttpsUrl(item.url);
      anchor.target = "_blank";
      anchor.rel = "noopener";
      anchor.textContent = `${item.title || "Public BMA source"}${item.year ? ` · ${item.year}` : ""} ↗`;
      if (item.description) anchor.title = item.description;
      container.append(anchor);
    }
  }

  function updateComparison(results) {
    const rows = Object.entries(scenarios).map(([id, name]) => {
      const r = results[id];
      const status = r?.status || (r ? "Recorded" : lastState?.scenarios?.[id]?.supported === false ? "Not supported" : "Not run");
      const values = r ? [numeric(r.mean_delay_s), numeric(r.p95_delay_s), count(r.stops), numeric(r.max_queue_m), count(r.spillback_events), numeric(r.bus_delay_s), numeric(r.ped_wait_s)] : ["—","—","—","—","—","—","—"];
      return `<tr><td>${esc(name)}</td>${values.map(value=>`<td>${value}</td>`).join("")}<td>${esc(status)}</td></tr>`;
    }).join("");
    $("compare-body").innerHTML = rows;
    const recorded = Object.values(results).filter(result=>result && result.status !== "running").length;
    $("compare-status").textContent = recorded ? `${recorded} POLICY RUN${recorded === 1 ? "" : "S"} RECORDED` : "NO RUNS RECORDED";
  }

  function drawNetwork(network, vehicles, pedestrians, phoneVehicleId, signal) {
    const width = 1000, height = 560, margin = 62;
    const edges = network?.edges || [];
    const junctions = network?.corridor_intersections?.length ? network.corridor_intersections : (network?.intersections || []);
    const bounds = network?.bounds || {minX:0,maxX:600,minY:-40,maxY:40};
    const boundsKey = [bounds.minX,bounds.maxX,bounds.minY,bounds.maxY].join(",");
    const junctionKey = junctions.map(n=>`${n.id}:${n.x}:${n.y}:${n.traffic_light}`).join("|");
    const networkKey = [network?.source || network?.file || network?.label || network?.kind || "fallback",network?.file || "",network?.kind || "",edges.length,boundsKey,junctionKey].join("|");
    const signalNodesKey = junctions.map(n=>`${n.id}:${n.phase_state || ""}`).join("|");
    const targetSignalId = signal?.traffic_light_id || signal?.tls_id || signal?.junction_id || signal?.id || "";
    const signalKey = [signal?.phase,signal?.vehicle_state,signal?.pedestrian_state,targetSignalId,signalNodesKey].join("|");
    const vehicleKey = vehicles.map(v=>[v.id,v.x,v.y,v.angle,v.speed,v.type,v.id===phoneVehicleId].join(",")).join("|");
    const pedestrianKey = pedestrians.map(p=>[p.id,p.x,p.y,p.waiting].join(",")).join("|");
    const agentKey = `${vehicleKey}::${pedestrianKey}`;
    const networkChanged = networkKey !== cachedStaticMap.key;
    const signalChanged = networkChanged || signalKey !== lastSignalMapKey;
    const agentsChanged = networkChanged || agentKey !== lastAgentMapKey;
    if (!networkChanged && !signalChanged && !agentsChanged) return;

    if (networkChanged) {
      const sx = width - margin * 2, sy = height - margin * 2;
      const dx = Math.max(1,bounds.maxX-bounds.minX), dy = Math.max(1,bounds.maxY-bounds.minY);
      const scale = Math.min(sx/dx,sy/dy);
      const ox = margin + (sx-dx*scale)/2, oy = margin + (sy-dy*scale)/2;
      const project = (p) => [ox+(p[0]-bounds.minX)*scale, height-(oy+(p[1]-bounds.minY)*scale)];
      let roads = "", nodes = "", signalPositions = [], schematicSignal = null;
      if (edges.length) {
        for (const e of edges) {
          const shape = e.shape || [];
          if (shape.length < 2) continue;
          const d = shape.map((p,i)=>{const [x,y]=project(p);return `${i?"L":"M"}${x.toFixed(2)},${y.toFixed(2)}`}).join(" ");
          roads += `<path class="road-edge" d="${d}"/><path class="road-centre" d="${d}"/>`;
        }
        for (const n of junctions) {
          const [x,y]=project([n.x,n.y]);
          const displayName = n.corridor_index ? `J${n.corridor_index}` : (n.name || n.id);
          nodes += `<circle class="junction-node ${n.traffic_light?"active":""}" cx="${x}" cy="${y}" r="${n.traffic_light?8:5}"/><text class="road-label" x="${x+11}" y="${y-10}">${esc(displayName)}</text>`;
          if(n.traffic_light) signalPositions.push({id:n.id,x:x+20,y:y-8});
        }
      } else if (network?.kind === "schematic" || !connected) {
        // Schematic geometry is shown only as a labeled fallback; no moving agents are invented.
        const y=height/2;
        roads = `<path class="road-edge" d="M82 ${y} H918"/><path class="road-centre" d="M82 ${y} H918"/><path class="road-outline" d="M82 ${y-22} H918 M82 ${y+22} H918"/><line class="stop-line" x1="490" y1="${y-30}" x2="490" y2="${y+30}"/><line class="zebra" x1="500" y1="${y-26}" x2="500" y2="${y+26}"/><line class="zebra" x1="509" y1="${y-26}" x2="509" y2="${y+26}"/><line class="zebra" x1="518" y1="${y-26}" x2="518" y2="${y+26}"/><circle class="junction-node active" cx="504" cy="${y}" r="9"/><text class="road-label" x="84" y="${y-40}">PHAYA THAI RD · MODEL GEOMETRY</text><text class="road-label" x="470" y="${y+58}">PEDESTRIAN CROSSING</text>`;
        schematicSignal = {x:535,y:y-10};
      }
      els.road.innerHTML = roads;
      els.nodes.innerHTML = nodes;
      cachedStaticMap = {key:networkKey,project,signalPositions,schematicSignal};
      lastSignalMapKey = null;
      lastAgentMapKey = null;
    }

    if (signalChanged) {
      let lamps = "";
      const currentSignalStates = new Map(junctions.map(n=>[String(n.id),n.phase_state||""]));
      for (const point of cachedStaticMap.signalPositions) {
        let phaseState = currentSignalStates.get(String(point.id)) || "";
        if (targetSignalId && String(point.id) === String(targetSignalId)) phaseState = signal.vehicle_state || phaseState;
        else if (!targetSignalId && cachedStaticMap.signalPositions.length === 1) phaseState = signal.vehicle_state || phaseState;
        lamps += signalGlyph(point.x,point.y,phaseState);
      }
      if (cachedStaticMap.schematicSignal) lamps = signalGlyph(cachedStaticMap.schematicSignal.x,cachedStaticMap.schematicSignal.y,signal.vehicle_state||"");
      els.signals.innerHTML = lamps;
      lastSignalMapKey = signalKey;
    }

    if (agentsChanged) {
      let agents = "";
      const project = cachedStaticMap.project;
      for(const v of vehicles){
        const [x,y]=project([Number(v.x)||0,Number(v.y)||0]);
        const type=String(v.type||"car").toLowerCase();
        const klass=type.includes("moto")||type==="m"?"moto":type.includes("bus")||type==="b"?"bus":type.includes("taxi")||type==="t"?"taxi":"car";
        const angle=-Number(v.angle||0)*Math.PI/180;
        const r=klass==="bus"?6:klass==="moto"?3.2:4.2;
        const selected = v.id === phoneVehicleId ? " agent-phone" : "";
        agents += `<circle class="agent ${klass}${selected}" cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="${r}" transform="rotate(${angle*180/Math.PI} ${x} ${y})"><title>${esc(v.id)} · ${esc(type)} · ${numeric(v.speed)} m/s</title></circle>`;
      }
      for(const p of pedestrians){
        const [x,y]=project([Number(p.x)||0,Number(p.y)||0]);
        agents += `<circle class="agent ped" cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="3.2"><title>${esc(p.id)}${p.waiting?" · waiting":""}</title></circle>`;
      }
      els.agents.innerHTML = agents;
      lastAgentMapKey = agentKey;
    }
  }

  function signalGlyph(x,y,state){
    const s=String(state).toLowerCase();
    const c=s.includes("g")?"green":s.includes("y")?"amber":s.includes("r")?"red":"";
    return `<g transform="translate(${x},${y})"><rect class="signal-box" x="0" y="0" width="12" height="31" rx="5"/><circle class="signal-dot ${c==="red"?"red":""}" cx="6" cy="7" r="2.3"/><circle class="signal-dot ${c==="amber"?"amber":""}" cx="6" cy="15.5" r="2.3"/><circle class="signal-dot ${c==="green"?"green":""}" cx="6" cy="24" r="2.3"/></g>`;
  }

  async function command(action, extra={}) {
    try {
      const res = await fetch(`${API}/api/control`, { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({action, ...extra}) });
      const json = await res.json().catch(()=>({}));
      if (!res.ok) throw new Error(json.error || `Controller rejected ${action} (${res.status})`);
      await poll();
    } catch(e) { setOffline(`${e.message}. Start the bridge from the project folder and retry.`); }
  }

  async function poll() {
    try {
      const endpoint = cachedNetwork ? `${API}/api/state?include_network=0` : `${API}/api/state`;
      const res = await fetch(endpoint, { cache:"no-store" });
      if (!res.ok) throw new Error(`Local bridge returned ${res.status}`);
      lastState = await res.json();
      setOnline(lastState);
    } catch(e) { setOffline(`${e.message}. Open this page through the local live server.`); }
  }

  els.start.addEventListener("click", () => command("start", {scenario:selectedScenario, seed:Number($("seed-input").value)||1}));
  els.pause.addEventListener("click", () => command(lastState?.running ? "pause" : "resume"));
  els.reset.addEventListener("click", () => command("reset", {scenario:selectedScenario, seed:Number($("seed-input").value)||1}));
  document.querySelectorAll("[data-scenario]").forEach(button => button.addEventListener("click", () => {
    if(button.disabled) return;
    selectedScenario=button.dataset.scenario;
    document.querySelectorAll("[data-scenario]").forEach(b=>b.classList.toggle("selected",b===button));
    if(connected) command("scenario",{scenario:selectedScenario,seed:Number($("seed-input").value)||1});
  }));
  $("reference-visible").addEventListener("change", event => {
    showReference = event.target.checked;
    updateReference(lastState?.data_provenance || {}, lastState?.metrics || {}, lastState?.sim_time);
  });
  $("fit-button").addEventListener("click",()=>els.map.setAttribute("viewBox","0 0 1000 560"));
  window.addEventListener("beforeunload",()=>{ if(dragTarget) postDrive({steer:0,throttle:0,brake:1}); });
  async function postDrive(input){try{await fetch(`${API}/api/drive`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(input)});}catch{}}
  window.SafeCrossControl={postDrive, getState:()=>lastState};
  poll();
  setInterval(poll,500);
})();

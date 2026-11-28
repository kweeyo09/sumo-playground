(() => {
  const API = "";
  const $ = (id) => document.getElementById(id);
  const els = {
    status: $("engine-status"), session: $("session-label"), hint: $("control-hint"), start: $("start-button"), pause: $("pause-button"), reset: $("reset-button"),
    time: $("sim-time"), map: $("network-map"), road: $("road-layer"), nodes: $("junction-layer"), signals: $("signal-layer"), agents: $("agent-layer"), overlay: $("map-overlay"),
    site: $("site-name"), siteNote: $("site-note"), mapTag: $("map-tag"), mapCoordinate: $("map-coordinate"), source: $("network-source"), count: $("agent-count"), phasePill: $("phase-pill"), phase: $("phase-label"), phaseDetail: $("phase-detail"),
    pedCalls: $("ped-call-count"), pedCount: $("ped-wait-count"), pedWait: $("ped-wait-time"),
  };
  const scenarios = { baseline: "Fixed-time baseline", proposal: "Pedestrian-first + moto lead", responsive: "Sensor-responsive" };
  const colors = { red: "red", amber: "amber", green: "green", f: "red", r: "red", y: "amber", g: "green" };
  let connected = false, lastState = null, lastPollAt = 0, selectedScenario = "baseline", dragTarget = null;

  const fmtTime = (seconds) => {
    const t = Math.max(0, Math.floor(Number(seconds) || 0));
    return `${String(Math.floor(t / 60)).padStart(2,"0")}:${String(t % 60).padStart(2,"0")}`;
  };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const numeric = (v, unit="") => Number.isFinite(Number(v)) ? `${Number(v).toFixed(1)}${unit}` : "—";

  function setOffline(error) {
    connected = false;
    els.status.classList.remove("connected");
    els.status.innerHTML = "<i></i><b>ENGINE OFFLINE</b>";
    els.session.textContent = "NOT CONNECTED";
    els.hint.textContent = error || "Start the local bridge to connect this screen to TraCI.";
    els.start.disabled = false;
    els.pause.disabled = true;
    els.reset.disabled = true;
    els.overlay.classList.remove("hidden");
    $("map-coordinate").textContent = "TraCI feed not connected";
  }

  function setOnline(state) {
    connected = !!state.connected;
    els.status.classList.toggle("connected", connected);
    els.status.innerHTML = connected ? "<i></i><b>TRACI CONNECTED</b>" : "<i></i><b>ENGINE OFFLINE</b>";
    els.session.textContent = state.running ? "RUNNING" : connected ? "PAUSED" : "NOT CONNECTED";
    els.hint.textContent = state.error || (connected ? "SUMO is the source of live vehicle, pedestrian and signal state." : "Start the local bridge to connect this screen to TraCI.");
    els.start.disabled = !!state.running;
    els.pause.disabled = !connected;
    els.pause.innerHTML = state.running ? "Ⅱ <span>Pause</span>" : "▶ <span>Resume</span>";
    els.reset.disabled = !connected;
    els.overlay.classList.toggle("hidden", connected);
    els.time.textContent = fmtTime(state.sim_time);
    els.site.textContent = state.network?.label || "Phaya Thai Road crossing";
    els.siteNote.textContent = state.network?.description || "One junction · SUMO schematic model";
    const tlsCount = state.network?.traffic_light_count;
    els.mapTag.textContent = state.network?.kind === "osm" ? `OSM NETWORK · ${tlsCount ?? "?"} SIGNAL${tlsCount === 1 ? "" : "S"}` : "SCHEMATIC · 600 M";
    els.source.textContent = state.network?.source || "Local SUMO network";
    els.count.textContent = String((state.vehicles?.length || 0) + (state.pedestrians?.length || 0));
    const interval = lastPollAt ? ((performance.now() - lastPollAt) / 1000).toFixed(2) : "—";
    lastPollAt = performance.now();
    $("step-rate").textContent = interval === "—" ? "—" : `${interval} s poll`;
    $("map-coordinate").textContent = state.network?.bounds ? `X ${Number(state.network.bounds.minX).toFixed(0)}–${Number(state.network.bounds.maxX).toFixed(0)} · Y ${Number(state.network.bounds.minY).toFixed(0)}–${Number(state.network.bounds.maxY).toFixed(0)}` : "SUMO model coordinates";
    drawNetwork(state.network, state.vehicles || [], state.pedestrians || [], state.phone_vehicle_id);
    updateSignal(state.signal || {});
    updateKpis(state.metrics || {});
    updateComparison(state.results || {});
    const proposal = document.querySelector('[data-scenario="proposal"]');
    if (proposal) {
      const supported = state.scenarios?.proposal?.supported;
      proposal.disabled = supported === false;
      proposal.querySelector(".policy-state").textContent = supported === false ? "NOT SUPPORTED" : supported === true ? "READY" : "CHECKING";
      proposal.querySelector(".policy-state").classList.toggle("pending", supported !== true);
      if (supported === false && state.scenarios.proposal.reason) $("policy-note").textContent = state.scenarios.proposal.reason;
    }
    for (const [id, title] of Object.entries(scenarios)) {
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
    els.phaseDetail.textContent = Number.isFinite(Number(signal.remaining_s)) ? `${numeric(signal.remaining_s)} s to phase change` : "Live controller telemetry";
    els.pedCalls.textContent = signal.ped_calls ?? "—";
    els.pedCount.textContent = signal.ped_waiting ?? lastState?.metrics?.ped_waiting ?? "—";
    els.pedWait.textContent = numeric(lastState?.metrics?.ped_wait_s, " s");
  }

  function updateKpis(m) {
    $("kpi-delay").innerHTML = `${numeric(m.mean_delay_s)}<small> sec avg</small>`;
    $("kpi-queue").innerHTML = `${numeric(m.max_queue_m)}<small> m</small>`;
    $("kpi-ped").innerHTML = `${numeric(m.ped_wait_s)}<small> sec avg</small>`;
    $("kpi-bus").innerHTML = `${numeric(m.bus_delay_s)}<small> sec avg</small>`;
    $("kpi-delay-delta").textContent = m.p95_delay_s == null ? "live estimate · waiting for trips" : `p95 ${numeric(m.p95_delay_s)} s`;
    $("kpi-queue-delta").textContent = m.spillback_events == null ? "spillback count pending" : `${m.spillback_events} spillback events`;
    $("kpi-ped-delta").textContent = m.ped_p95_wait_s == null ? "pedestrian high-percentile pending" : `p95 ${numeric(m.ped_p95_wait_s)} s`;
    $("kpi-bus-delta").textContent = m.bus_trips == null ? "bus trips pending" : `${m.bus_trips} buses measured`;
  }

  function updateComparison(results) {
    const rows = Object.entries(scenarios).map(([id, name]) => {
      const r = results[id];
      const values = r ? [numeric(r.mean_delay_s), numeric(r.max_queue_m), numeric(r.ped_wait_s), numeric(r.bus_delay_s)] : ["—","—","—","—"];
      const status = r ? "Recorded" : id === "proposal" && lastState?.scenarios?.proposal?.supported === false ? "Needs lane-phase model" : "Not run";
      return `<tr><td>${esc(name)}</td><td>${values[0]}</td><td>${values[1]}</td><td>${values[2]}</td><td>${values[3]}</td><td>${status}</td></tr>`;
    }).join("");
    $("compare-body").innerHTML = rows;
    const count = Object.keys(results).length;
    $("compare-status").textContent = count ? `${count} POLICY RUN${count === 1 ? "" : "S"} RECORDED` : "NO RUNS RECORDED";
  }

  function drawNetwork(network, vehicles, pedestrians, phoneVehicleId) {
    const width = 1000, height = 560, margin = 62;
    const edges = network?.edges || [];
    const points = edges.flatMap(e => e.shape || []);
    const bounds = network?.bounds || (points.length ? {
      minX: Math.min(...points.map(p=>p[0])), maxX: Math.max(...points.map(p=>p[0])), minY: Math.min(...points.map(p=>p[1])), maxY: Math.max(...points.map(p=>p[1]))
    } : {minX:0,maxX:600,minY:-40,maxY:40});
    const sx = width - margin * 2, sy = height - margin * 2;
    const dx = Math.max(1,bounds.maxX-bounds.minX), dy = Math.max(1,bounds.maxY-bounds.minY);
    const scale = Math.min(sx/dx,sy/dy);
    const ox = margin + (sx-dx*scale)/2, oy = margin + (sy-dy*scale)/2;
    const xy = (p) => [ox+(p[0]-bounds.minX)*scale, height-(oy+(p[1]-bounds.minY)*scale)];
    let roads = "", nodes = "", lamps = "", agents = "";
    if (edges.length) {
      for (const e of edges) {
        const shape = e.shape || [];
        if (shape.length < 2) continue;
        const d = shape.map((p,i)=>{const [x,y]=xy(p);return `${i?"L":"M"}${x.toFixed(2)},${y.toFixed(2)}`}).join(" ");
        roads += `<path class="road-edge" d="${d}"/><path class="road-centre" d="${d}"/>`;
      }
      for (const n of network.intersections || []) {
        const [x,y]=xy([n.x,n.y]);
        nodes += `<circle class="junction-node ${n.traffic_light?"active":""}" cx="${x}" cy="${y}" r="${n.traffic_light?8:5}"/><text class="road-label" x="${x+11}" y="${y-10}">${esc(n.id)}</text>`;
        if(n.traffic_light) lamps += signalGlyph(x+20,y-8,n.phase_state||"");
      }
    } else if (network?.kind === "schematic" || !connected) {
      // Schematic geometry is shown only as a labeled fallback; no moving agents are invented.
      const y=height/2;
      roads = `<path class="road-edge" d="M82 ${y} H918"/><path class="road-centre" d="M82 ${y} H918"/><path class="road-outline" d="M82 ${y-22} H918 M82 ${y+22} H918"/><line class="stop-line" x1="490" y1="${y-30}" x2="490" y2="${y+30}"/><line class="zebra" x1="500" y1="${y-26}" x2="500" y2="${y+26}"/><line class="zebra" x1="509" y1="${y-26}" x2="509" y2="${y+26}"/><line class="zebra" x1="518" y1="${y-26}" x2="518" y2="${y+26}"/><circle class="junction-node active" cx="504" cy="${y}" r="9"/><text class="road-label" x="84" y="${y-40}">PHAYA THAI RD · MODEL GEOMETRY</text><text class="road-label" x="470" y="${y+58}">PEDESTRIAN CROSSING</text>`;
      lamps = signalGlyph(535,y-10, lastState?.signal?.vehicle_state||"");
    }
    for(const v of vehicles){
      const [x,y]=xy([Number(v.x)||0,Number(v.y)||0]);
      const type=String(v.type||"car").toLowerCase();
      const klass=type.includes("moto")||type==="m"?"moto":type.includes("bus")||type==="b"?"bus":type.includes("taxi")||type==="t"?"taxi":"car";
      const angle=-Number(v.angle||0)*Math.PI/180;
      const r=klass==="bus"?6:klass==="moto"?3.2:4.2;
      const selected = v.id === phoneVehicleId ? " agent-phone" : "";
      agents += `<circle class="agent ${klass}${selected}" cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="${r}" transform="rotate(${angle*180/Math.PI} ${x} ${y})"><title>${esc(v.id)} · ${esc(type)} · ${numeric(v.speed)} m/s</title></circle>`;
    }
    for(const p of pedestrians){
      const [x,y]=xy([Number(p.x)||0,Number(p.y)||0]);
      agents += `<circle class="agent ped" cx="${x.toFixed(2)}" cy="${y.toFixed(2)}" r="3.2"><title>${esc(p.id)}${p.waiting?" · waiting":""}</title></circle>`;
    }
    els.road.innerHTML = roads;
    els.nodes.innerHTML = nodes;
    els.signals.innerHTML = lamps;
    els.agents.innerHTML = agents;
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
      const res = await fetch(`${API}/api/state`, { cache:"no-store" });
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
  $("fit-button").addEventListener("click",()=>els.map.setAttribute("viewBox","0 0 1000 560"));
  window.addEventListener("beforeunload",()=>{ if(dragTarget) postDrive({steer:0,throttle:0,brake:1}); });
  async function postDrive(input){try{await fetch(`${API}/api/drive`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(input)});}catch{}}
  window.SafeCrossControl={postDrive, getState:()=>lastState};
  poll();
  setInterval(poll,250);
})();

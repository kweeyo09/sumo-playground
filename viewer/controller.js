(() => {
  const $ = (id) => document.getElementById(id);
  const wheel = $("wheel"), throttle = $("throttle"), brake = $("brake");
  const connection = $("connection"), rideMessage = $("ride-message"), speedValue = $("speed-value");
  const drive = { steer: 0, throttle: 0, brake: 0 };
  let pointerStart = null, steerAngle = 0, sendTimer = null;

  function renderSteer() {
    drive.steer = Math.max(-1, Math.min(1, steerAngle / 120));
    wheel.style.transform = `rotate(${steerAngle}deg)`;
    wheel.setAttribute("aria-valuenow", drive.steer.toFixed(2));
    $("steer-readout").textContent = Math.abs(steerAngle) < 4 ? "CENTRE" : `${Math.abs(Math.round(steerAngle))}° ${steerAngle < 0 ? "LEFT" : "RIGHT"}`;
  }

  function sendDrive() {
    fetch("/api/drive", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(drive) })
      .then(response => response.ok ? response.json() : response.json().then(data => { throw new Error(data.error || "Controller unavailable"); }))
      .then(state => {
        connection.classList.add("connected");
        const live = state.running && state.drive_available;
        connection.innerHTML = live ? "<i></i> LIVE" : "<i></i> BRIDGE OK";
        rideMessage.textContent = live
          ? "Inputs are reaching the SUMO motorcycle."
          : state.connected
            ? "SUMO is connected. Start or resume the simulation in the control room."
            : "Phone reached the bridge. Start the SUMO simulation in the control room.";
        const vehicle = (state.vehicles || []).find(item => item.id === state.phone_vehicle_id);
        speedValue.textContent = Number.isFinite(Number(vehicle?.speed)) ? Math.round(Number(vehicle.speed) * 3.6) : "—";
      })
      .catch(error => {
        connection.classList.remove("connected");
        connection.innerHTML = "<i></i> NO LINK";
        rideMessage.textContent = `${error.message}. Open the phone URL shown in the control room; use the same Wi-Fi.`;
      });
  }

  function setPedal(which, value) {
    drive[which] = value;
    const button = which === "throttle" ? throttle : brake;
    button.classList.toggle("pressed", value > 0);
    if (value > 0) navigator.vibrate?.(12);
    sendDrive();
  }

  function hold(button, which) {
    button.addEventListener("pointerdown", event => {
      event.preventDefault();
      button.setPointerCapture?.(event.pointerId);
      setPedal(which, 1);
    });
    const release = event => {
      if (event) event.preventDefault();
      setPedal(which, 0);
    };
    button.addEventListener("pointerup", release);
    button.addEventListener("pointercancel", release);
    button.addEventListener("lostpointercapture", () => setPedal(which, 0));
    button.addEventListener("contextmenu", event => event.preventDefault());
  }

  wheel.addEventListener("pointerdown", event => {
    event.preventDefault();
    wheel.setPointerCapture(event.pointerId);
    pointerStart = Math.atan2(event.clientY - (wheel.getBoundingClientRect().top + wheel.clientHeight / 2), event.clientX - (wheel.getBoundingClientRect().left + wheel.clientWidth / 2));
    steerAngle = 0;
  });
  wheel.addEventListener("pointermove", event => {
    if (pointerStart === null) return;
    const rect = wheel.getBoundingClientRect();
    const angle = Math.atan2(event.clientY - (rect.top + rect.height / 2), event.clientX - (rect.left + rect.width / 2));
    let delta = (angle - pointerStart) * 180 / Math.PI;
    if (delta > 180) delta -= 360;
    if (delta < -180) delta += 360;
    steerAngle = Math.max(-120, Math.min(120, delta));
    renderSteer();
    sendDrive();
  });
  function centreWheel() { pointerStart = null; steerAngle = 0; renderSteer(); sendDrive(); }
  wheel.addEventListener("pointerup", centreWheel);
  wheel.addEventListener("pointercancel", centreWheel);
  wheel.addEventListener("lostpointercapture", () => { if (pointerStart !== null) centreWheel(); });
  wheel.addEventListener("keydown", event => {
    if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      steerAngle = Math.max(-120, Math.min(120, steerAngle + (event.key === "ArrowLeft" ? -15 : 15)));
      renderSteer(); sendDrive();
    } else if (event.key === "Home") { event.preventDefault(); centreWheel(); }
  });

  hold(throttle, "throttle");
  hold(brake, "brake");
  sendTimer = window.setInterval(sendDrive, 250);
  window.addEventListener("pagehide", () => {
    clearInterval(sendTimer);
    navigator.sendBeacon?.("/api/drive", new Blob([JSON.stringify({ steer: 0, throttle: 0, brake: 0 })], { type: "application/json" }));
  });

  fetch("/api/state?include_network=0").then(response => response.json()).then(state => {
    connection.classList.add("connected");
    connection.innerHTML = state.running && state.drive_available ? "<i></i> LIVE" : "<i></i> BRIDGE OK";
    rideMessage.textContent = state.running && state.drive_available
      ? "Inputs are reaching the SUMO motorcycle."
      : "Phone reached the bridge. Start the SUMO simulation in the control room.";
  }).catch(error => {
    connection.classList.remove("connected");
    connection.innerHTML = "<i></i> NO LINK";
    rideMessage.textContent = `${error.message}. Open the phone URL shown in the control room; use the same Wi-Fi.`;
  });
})();

// Staffing planner: enter a day's calls and a service target, get agents on the phones and staff to schedule.
// Erlang C here matches kitchener_ops.demand.staffing (tests/test_staffing_js.py checks them against each other).
// Defaults and the simulation calibration come from data.js (window.KOPS_DATA.calls.planner), built by `kops site`.
(function () {
  "use strict";
  // ---------- queueing maths ----------
  function erlangC(agents, traffic) {
    if (traffic <= 0) return 0;
    if (agents <= traffic) return 1;
    let b = 1;  // Erlang B by the stable recurrence, then converted to Erlang C
    for (let k = 1; k <= agents; k++) b = (traffic * b) / (k + traffic * b);
    return (agents * b) / (agents - traffic * (1 - b));
  }
  function serviceLevel(agents, traffic, handleS, withinS) {
    if (traffic <= 0) return 1;
    if (agents <= traffic) return 0;
    return 1 - erlangC(agents, traffic) * Math.exp((-(agents - traffic) * withinS) / handleS);
  }
  function agentsNeeded(perHour, handleS, withinS, target) {
    const traffic = (perHour * handleS) / 3600;
    if (traffic <= 0) return 0;
    let n = Math.max(1, Math.floor(traffic) + 1);
    while (serviceLevel(n, traffic, handleS, withinS) < target) n++;
    return n;
  }
  window.KOPS_STAFFING = { erlangC, serviceLevel, agentsNeeded };  // for tests

  const host = typeof document !== "undefined" && document.getElementById("staffing-planner");
  const P = window.KOPS_DATA && window.KOPS_DATA.calls && window.KOPS_DATA.calls.planner;
  if (!host || !P) { if (host) host.closest("section").hidden = true; return; }

  // ---------- controls ----------
  const fields = [
    { key: "calls", label: "Calls in the day", min: 20, max: 2000, step: 5, value: Math.round(P.calls_per_day / 5) * 5, fmt: (v) => v.toLocaleString("en-CA") },
    { key: "handle", label: "Average handle time (minutes)", min: 0.5, max: 15, step: 0.1, value: Math.round(P.handle_s / 6) / 10, fmt: (v) => v.toFixed(1) },
    { key: "hours", label: "Hours the line is open", min: 1, max: 24, step: 0.5, value: 8.5, fmt: (v) => v.toFixed(1) },
    { key: "target", label: "Answered within the threshold (%)", min: 50, max: 95, step: 5, value: 80, fmt: (v) => v + "%" },
    { key: "within", label: "Threshold (seconds)", min: 10, max: 120, step: 5, value: 30, fmt: (v) => v + " s" },
    { key: "shrink", label: "Shrinkage: paid time off the phones (%)", min: 0, max: 50, step: 5, value: 30, fmt: (v) => v + "%" },
  ];
  const state = Object.fromEntries(fields.map((f) => [f.key, f.value]));
  const controls = document.createElement("div");
  controls.className = "staff-controls";
  host.appendChild(controls);
  for (const f of fields) {
    const id = "staff-" + f.key;
    const wrap = document.createElement("label");
    wrap.className = "planner-budget";
    wrap.htmlFor = id;
    wrap.innerHTML = `<span>${f.label}</span><b></b>`;
    const input = document.createElement("input");
    Object.assign(input, { type: "range", id, min: f.min, max: f.max, step: f.step, value: f.value });
    wrap.appendChild(input);
    controls.appendChild(wrap);
    const out = wrap.querySelector("b");
    const sync = () => { state[f.key] = +input.value; out.textContent = f.fmt(state[f.key]); update(); };
    input.addEventListener("input", sync);
    out.textContent = f.fmt(f.value);
  }

  const tiles = document.createElement("div");
  tiles.className = "tiles";
  tiles.setAttribute("aria-live", "polite");
  host.appendChild(tiles);
  const grid = document.createElement("div");
  grid.className = "grid2";
  host.appendChild(grid);
  const curveCard = document.createElement("div");
  curveCard.className = "card";
  curveCard.innerHTML = "<h3>Service level by agents on the phones</h3><div class=\"sub\">Erlang C, average hour</div>";
  const table = document.createElement("table");
  curveCard.appendChild(table);
  grid.appendChild(curveCard);
  const notes = document.createElement("div");
  notes.className = "card";
  grid.appendChild(notes);

  const one = (v) => v.toLocaleString("en-CA", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
  function tile(label, value, note) {
    const t = document.createElement("div");
    t.className = "tile";
    t.innerHTML = `<div class="label"></div><div class="value"></div><div class="note"></div>`;
    t.querySelector(".label").textContent = label;
    t.querySelector(".value").textContent = value;
    t.querySelector(".note").textContent = note;
    tiles.appendChild(t);
  }

  function update() {
    const handleS = state.handle * 60, perHour = state.calls / state.hours, traffic = (perHour * handleS) / 3600;
    const target = state.target / 100, keep = 1 - state.shrink / 100;
    const erlang = agentsNeeded(perHour, handleS, state.within, target);
    const calibrated = erlang / P.erlang_over_sim;
    tiles.textContent = "";
    tile("Workload, everyone busy", one(traffic) + " agents", `${one(perHour)} calls an hour × ${state.handle.toFixed(1)} min: the floor, with no queue at all`);
    tile("Erlang C for the target", erlang + " agents", `On the phones; schedule ${Math.ceil(erlang / keep)} after shrinkage. Assumes nobody hangs up, so it runs high`);
    tile("Calibrated on City data", "about " + one(calibrated), `On the phones; schedule about ${one(calibrated / keep)}. Erlang C asked for ${P.erlang_over_sim.toFixed(1)}× what the call-by-call simulation needed in ${window.KOPS_DATA.calls.yearly[0].year}–${P.year}`);

    table.textContent = "";
    const head = table.insertRow();
    for (const h of ["agents on phones", `answered within ${state.within} s`, "callers who wait", "scheduled"]) {
      const th = document.createElement("th"); th.textContent = h; head.appendChild(th);
    }
    const start = Math.max(1, Math.ceil(traffic + 0.01));
    for (let n = start; n < start + 6; n++) {
      const r = table.insertRow();
      if (n === erlang) r.className = "on";
      const sl = serviceLevel(n, traffic, handleS, state.within);
      for (const v of [n, (sl * 100).toFixed(0) + "%", (erlangC(n, traffic) * 100).toFixed(0) + "%", Math.ceil(n / keep)]) r.insertCell().textContent = v;
    }
    notes.innerHTML = `<h3>How to read this</h3>
      <p class="fine">Defaults are the main phone queue's ${P.year} weekday average (${Math.round(P.calls_per_day)} calls, ${(P.handle_s / 60).toFixed(1)} min handle time) and the City's 80% in 30 seconds target; opening hours and shrinkage are assumptions.</p>
      <p class="fine">Calls are spread evenly over the open hours here. Real calls peak mid-morning, so the busiest hour needs more agents than this average; the report's hourly plan handles that.</p>
      <p class="fine">Erlang C is the standard formula, but it assumes callers never hang up and arrive at a steady rate. The project's queue simulation, fitted to the City's published waits, needed fewer agents for the same target, which gives the calibrated figure. It is a rough correction from one queue's history, not a rule.</p>`;
  }
  update();
})();

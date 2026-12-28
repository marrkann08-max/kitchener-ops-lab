// Renewal planner: pick a yearly budget and a rule, see which mains the first years renew and what it buys.
// Data comes from map-data.js (window.KOPS_MAP), built by `kops site` from the network report's tables.
(function () {
  "use strict";
  const M = window.KOPS_MAP;
  const host = document.getElementById("planner");
  if (!M || !host) { if (host) host.closest("section").hidden = true; return; }

  const css = (name) => getComputedStyle(document.querySelector(".viz-root")).getPropertyValue(name).trim();
  const pct = (v) => (v * 100).toFixed(0) + "%";
  // Text from the data (street names, rule names) is escaped before it goes into any HTML.
  const esc = (v) => String(v).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const num = (v, d = 0) => Number(v).toLocaleString("en-CA", { maximumFractionDigits: d, minimumFractionDigits: d });
  const colorVars = ["--series-1", "--series-2", "--series-3", "--series-4"];
  const S = M.segments, L = M.lines, n = L.length / 5;
  const state = { budget: M.budgets.indexOf(M.budgets.reduce((a, b) => (Math.abs(b - 8.3) < Math.abs(a - 8.3) ? b : a))), rule: 2 };

  // ---------- controls ----------
  const controls = document.createElement("div");
  controls.className = "planner-controls";
  controls.innerHTML = `<label class="planner-budget">Budget for City-owned mains <b></b>
      <input type="range" min="0" max="${M.budgets.length - 1}" step="1" aria-label="Yearly renewal budget"></label>
    <div class="planner-rules" role="radiogroup" aria-label="Rule that picks what to renew"></div>`;
  host.appendChild(controls);
  const slider = controls.querySelector("input"), budgetLabel = controls.querySelector("b");
  slider.value = state.budget;
  const ruleBox = controls.querySelector(".planner-rules");
  const ruleButtons = M.rules.map((r, i) => {
    const b = document.createElement("button");
    b.type = "button"; b.setAttribute("role", "radio");
    b.innerHTML = `<i style="background:var(${colorVars[i]})"></i>${esc(r.name)}`;
    b.addEventListener("click", () => { state.rule = i; update(); });
    ruleBox.appendChild(b);
    return b;
  });
  slider.addEventListener("input", () => { state.budget = +slider.value; update(); });

  // ---------- layout ----------
  const grid = document.createElement("div");
  grid.className = "grid2";
  host.appendChild(grid);
  const mapCard = document.createElement("div");
  mapCard.className = "card planner-map";
  mapCard.innerHTML = `<h3>Mains renewed in the first ${M.plan_years} years</h3><div class="sub">Every City main in grey; hover a coloured street for detail</div>`;
  const canvas = document.createElement("canvas");
  canvas.setAttribute("role", "img");
  mapCard.appendChild(canvas);
  const tip = document.createElement("div");
  tip.className = "tip";
  mapCard.appendChild(tip);
  grid.appendChild(mapCard);
  const side = document.createElement("div");
  side.className = "card planner-side";
  grid.appendChild(side);

  // ---------- geometry ----------
  let xMax = 0, yMax = 0;
  for (let k = 0; k < n; k++) {
    xMax = Math.max(xMax, L[5 * k + 1], L[5 * k + 3]);
    yMax = Math.max(yMax, L[5 * k + 2], L[5 * k + 4]);
  }
  let year = new Map();  // segment -> renewal year under the current plan
  let view = null;

  function draw() {
    const W = Math.max(mapCard.clientWidth - 32, 260), H = Math.round(W * Math.min(yMax / xMax, 1.25));
    const dpr = window.devicePixelRatio || 1;
    canvas.width = W * dpr; canvas.height = H * dpr;
    canvas.style.width = W + "px"; canvas.style.height = H + "px";
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const s = Math.min(W / xMax, H / yMax) * 0.98, ox = (W - xMax * s) / 2, oy = (H - yMax * s) / 2;
    const X = (x) => ox + x * s, Y = (y) => H - (oy + y * s);
    view = { X, Y, s };
    ctx.lineCap = "round";
    ctx.strokeStyle = css("--axis"); ctx.lineWidth = 0.8;
    ctx.beginPath();
    for (let k = 0; k < n; k++) {
      if (year.has(L[5 * k])) continue;
      ctx.moveTo(X(L[5 * k + 1]), Y(L[5 * k + 2])); ctx.lineTo(X(L[5 * k + 3]), Y(L[5 * k + 4]));
    }
    ctx.stroke();
    ctx.strokeStyle = css(colorVars[state.rule]); ctx.lineWidth = 2.6;
    ctx.beginPath();
    for (let k = 0; k < n; k++) {
      if (!year.has(L[5 * k])) continue;
      ctx.moveTo(X(L[5 * k + 1]), Y(L[5 * k + 2])); ctx.lineTo(X(L[5 * k + 3]), Y(L[5 * k + 4]));
    }
    ctx.stroke();
    canvas.setAttribute("aria-label", `Map of Kitchener's water mains with ${year.size} road segments renewed in the first ${M.plan_years} years highlighted`);
  }

  // ---------- hover: nearest highlighted line ----------
  function nearest(px, py) {
    let best = -1, bd = 64;  // within 8 px
    for (let k = 0; k < n; k++) {
      const seg = L[5 * k];
      if (!year.has(seg)) continue;
      const x1 = view.X(L[5 * k + 1]), y1 = view.Y(L[5 * k + 2]), x2 = view.X(L[5 * k + 3]), y2 = view.Y(L[5 * k + 4]);
      const dx = x2 - x1, dy = y2 - y1, len = dx * dx + dy * dy;
      const t = len ? Math.max(0, Math.min(1, ((px - x1) * dx + (py - y1) * dy) / len)) : 0;
      const d = (px - x1 - t * dx) ** 2 + (py - y1 - t * dy) ** 2;
      if (d < bd) { bd = d; best = seg; }
    }
    return best;
  }
  canvas.addEventListener("pointermove", (e) => {
    const r = canvas.getBoundingClientRect(), cb = mapCard.getBoundingClientRect();
    const seg = nearest(e.clientX - r.left, e.clientY - r.top);
    if (seg < 0) { tip.style.opacity = 0; return; }
    const rows = [["Renewed in year", year.get(seg) + 1], ["Length", num(S.km[seg] * 1000) + " m"],
      ["Expected breaks a year", num(S.rate[seg], 2)], ["Customers out per break", S.customers[seg] || "–"],
      ["Installed", S.installed[seg] || "–"], ["Cost", "$" + num(S.cost[seg] / 1e6, 2) + "M"]];
    tip.innerHTML = `<div class="t">${esc(S.street[seg] || "Unnamed street")}</div>` +
      rows.map(([k, v]) => `<div class="row"><b>${esc(v)}</b><span>${esc(k)}</span></div>`).join("");
    const x = e.clientX - cb.left, y = e.clientY - cb.top;
    tip.style.left = Math.min(x + 14, cb.width - 200) + "px"; tip.style.top = y + 14 + "px"; tip.style.opacity = 1;
  });
  canvas.addEventListener("pointerleave", () => { tip.style.opacity = 0; });

  // ---------- numbers beside the map ----------
  function update() {
    const b = state.budget, rule = M.rules[state.rule].key;
    budgetLabel.textContent = `$${M.budgets[b]}M a year`;
    ruleButtons.forEach((el, i) => el.setAttribute("aria-checked", i === state.rule));
    year = new Map(M.plans[rule][b].map(([j, y]) => [j, y]));
    const O = M.outcomes;
    const km = [...year.keys()].reduce((a, j) => a + S.km[j], 0);
    const others = M.rules.map((r) => ({ name: r.name, v: O.chance_over_target[r.key][b], b: O.breaks[r.key][b] }));
    side.innerHTML = `<h3>${esc(M.rules[state.rule].name)} at $${M.budgets[b]}M a year</h3>
      <div class="sub">Over 20 simulated years</div>
      <div class="planner-stat"><span>Chance a year misses 9.0 breaks per 100 km</span><b>${pct(O.chance_over_target[rule][b])}</b></div>
      <div class="planner-stat"><span>Expected breaks over 20 years</span><b>${num(O.breaks[rule][b])}</b></div>
      <div class="planner-stat"><span>Customer outages over 20 years</span><b>${num(O.customer_outages[rule][b])}</b></div>
      <div class="planner-stat"><span>Main renewed in the first ${M.plan_years} years</span><b>${num(km, 1)} km</b></div>
      <table><thead><tr><th>Same budget, other rules</th><th>Misses target</th><th>Breaks</th></tr></thead><tbody>
      ${others.map((o, i) => `<tr${i === state.rule ? ' class="on"' : ""}><td>${esc(o.name)}</td><td>${pct(o.v)}</td><td>${num(o.b)}</td></tr>`).join("")}
      </tbody></table>
      <p class="fine">With no renewal at all: ${pct(O.chance_over_target[rule][0])} chance a year misses the target. Expected values from the network report's simulation; renewal at $1,515 a metre.</p>`;
    draw();
  }
  window.addEventListener("resize", draw);
  document.getElementById("theme")?.addEventListener("click", () => setTimeout(draw, 0));
  update();
})();

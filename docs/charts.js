// Charts for the results page. Plain SVG, no libraries. Data comes from data.js (window.KOPS_DATA).
(function () {
  "use strict";
  const D = window.KOPS_DATA;
  const NS = "http://www.w3.org/2000/svg";

  // ---------- helpers ----------
  function svgEl(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function htmlEl(tag, cls, parent, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }
  const pct = (v, d = 0) => (v === null || v === undefined ? "–" : (v * 100).toFixed(d) + "%");
  const num = (v, d = 0) => (v === null || v === undefined ? "–" : Number(v).toLocaleString("en-CA", { maximumFractionDigits: d, minimumFractionDigits: d }));
  const compact = (v) => (Math.abs(v) >= 10000 ? (v / 1000).toLocaleString("en-CA", { maximumFractionDigits: 0 }) + "K" : num(v));
  function niceMax(v) {
    if (v <= 0) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p;
    return 10 * p;
  }
  const monthLabel = (iso) => new Date(iso + "T00:00:00").toLocaleDateString("en-CA", { month: "short", year: "numeric" });

  function tile(parent, label, value, note) {
    const t = htmlEl("div", "tile", parent);
    htmlEl("div", "label", t, label);
    htmlEl("div", "value", t, value);
    if (note) htmlEl("div", "note", t, note);
  }

  function legend(parent, items) {
    const l = htmlEl("div", "legend", parent);
    for (const it of items) {
      const s = htmlEl("span", "", l);
      const k = htmlEl("i", it.kind === "dash" ? "key-dash" : it.kind === "rect" ? "key-rect" : "key-line", s);
      if (it.color) k.style.background = it.color;
      s.appendChild(document.createTextNode(it.name));
    }
  }

  function tableView(parent, title, columns, rows) {
    const d = htmlEl("details", "", parent);
    htmlEl("summary", "", d, title);
    const w = htmlEl("div", "table-wrap", d);
    const t = htmlEl("table", "", w);
    const hr = htmlEl("tr", "", htmlEl("thead", "", t));
    for (const c of columns) htmlEl("th", "", hr, c.label);
    const tb = htmlEl("tbody", "", t);
    for (const r of rows) {
      const tr = htmlEl("tr", "", tb);
      for (const c of columns) htmlEl("td", "", tr, c.fmt ? c.fmt(r[c.key], r) : String(r[c.key] ?? ""));
    }
  }

  function tooltip(card) {
    const tip = htmlEl("div", "tip", card);
    tip.setAttribute("role", "status");
    return {
      show(x, y, title, rows) {
        tip.textContent = "";
        htmlEl("div", "t", tip, title);
        for (const r of rows) {
          const row = htmlEl("div", "row", tip);
          if (r.color) {
            const k = htmlEl("i", r.dash ? "key-dash" : "key-line", row);
            if (!r.dash) k.style.background = r.color;
          }
          htmlEl("b", "", row, r.value);
          htmlEl("span", "", row, r.name);
        }
        const cw = card.clientWidth, tw = tip.offsetWidth || 160;
        tip.style.left = Math.min(Math.max(x + 14, 8), cw - tw - 8) + "px";
        tip.style.top = Math.max(y - 10, 8) + "px";
        tip.style.opacity = 1;
      },
      hide() { tip.style.opacity = 0; },
    };
  }

  const css = (name) => getComputedStyle(document.querySelector(".viz-root")).getPropertyValue(name).trim();

  // ---------- line chart with crosshair ----------
  // opts: { x: [labels], xFmt, series: [{name, colorVar, values}], ref: {name, values}, yFmt, yMax, height, xTicks }
  function lineChart(host, opts) {
    const card = host.closest(".card");
    const tip = tooltip(card);
    function draw() {
      host.querySelectorAll("svg").forEach((s) => s.remove());
      const W = Math.max(host.clientWidth, 280), H = opts.height || 260;
      const m = { t: 12, r: opts.rightPad || 16, b: 28, l: 44 };
      const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img", "aria-label": opts.label });
      host.appendChild(svg);
      const n = opts.x.length;
      const all = opts.series.flatMap((s) => s.values).concat(opts.ref ? opts.ref.values : []);
      const yMax = opts.yMax || niceMax(Math.max(...all.filter((v) => v !== null)));
      // opts.xNumeric: place points by their x value instead of evenly by index.
      const x0 = opts.x[0], x1 = opts.x[n - 1];
      const xs = opts.xNumeric ? (i) => m.l + ((opts.x[i] - x0) / (x1 - x0)) * (W - m.l - m.r) : (i) => m.l + (i / (n - 1)) * (W - m.l - m.r);
      const ys = (v) => H - m.b - (v / yMax) * (H - m.t - m.b);
      for (let k = 0; k <= 4; k++) {
        const v = (yMax * k) / 4, y = ys(v);
        svgEl("line", { x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: k === 0 ? css("--axis") : css("--grid"), "stroke-width": 1 }, svg);
        svgEl("text", { x: m.l - 6, y: y + 4, "text-anchor": "end", class: "tick" }, svg).textContent = opts.yFmt(v);
      }
      const ticks = opts.xTicks(n, W);
      for (const i of ticks) {
        svgEl("text", { x: xs(i), y: H - 8, "text-anchor": i === 0 ? "start" : i === n - 1 ? "end" : "middle", class: "tick" }, svg).textContent = opts.xFmt(opts.x[i]);
      }
      const path = (vals) => vals.map((v, i) => (v === null ? "" : `${i === 0 || vals[i - 1] === null ? "M" : "L"}${xs(i).toFixed(1)},${ys(v).toFixed(1)}`)).join("");
      if (opts.ref) {
        svgEl("path", { d: path(opts.ref.values), fill: "none", stroke: css("--text-secondary"), "stroke-width": 1.5, "stroke-dasharray": "6 4" }, svg);
      }
      for (const s of opts.series) {
        svgEl("path", { d: path(s.values), fill: "none", stroke: css(s.colorVar), "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
      }
      const cross = svgEl("line", { y1: m.t, y2: H - m.b, stroke: css("--axis"), "stroke-width": 1, opacity: 0 }, svg);
      const dots = opts.series.map((s) => svgEl("circle", { r: 4, fill: css(s.colorVar), stroke: css("--surface-1"), "stroke-width": 2, opacity: 0 }, svg));
      const hit = svgEl("rect", { x: m.l, y: m.t, width: W - m.l - m.r, height: H - m.t - m.b, fill: "transparent", tabindex: 0 }, svg);
      let focusIdx = n - 1;
      function at(i, px, py) {
        i = Math.max(0, Math.min(n - 1, i));
        focusIdx = i;
        const x = xs(i);
        cross.setAttribute("x1", x); cross.setAttribute("x2", x); cross.setAttribute("opacity", 1);
        opts.series.forEach((s, k) => {
          const v = s.values[i];
          dots[k].setAttribute("cx", x); dots[k].setAttribute("cy", v === null ? -99 : ys(v)); dots[k].setAttribute("opacity", v === null ? 0 : 1);
        });
        const rows = opts.series.map((s) => ({ name: s.name, value: opts.tipFmt(s.values[i]), color: css(s.colorVar) }));
        if (opts.ref) rows.push({ name: opts.ref.name, value: opts.tipFmt(opts.ref.values[i]), dash: true });
        const box = svg.getBoundingClientRect(), cb = card.getBoundingClientRect();
        tip.show(box.left - cb.left + (x / W) * box.width, py !== undefined ? py : box.top - cb.top + 20, opts.tipTitle(opts.x[i]), rows);
      }
      function off() { cross.setAttribute("opacity", 0); dots.forEach((d) => d.setAttribute("opacity", 0)); tip.hide(); }
      hit.addEventListener("pointermove", (e) => {
        const box = svg.getBoundingClientRect(), cb = card.getBoundingClientRect();
        const x = ((e.clientX - box.left) / box.width) * W;
        let i = Math.round(((x - m.l) / (W - m.l - m.r)) * (n - 1));
        if (opts.xNumeric) i = opts.x.reduce((best, _, k) => (Math.abs(xs(k) - x) < Math.abs(xs(best) - x) ? k : best), 0);
        at(i, undefined, e.clientY - cb.top);
      });
      hit.addEventListener("pointerleave", off);
      hit.addEventListener("focus", () => at(focusIdx));
      hit.addEventListener("blur", off);
      hit.addEventListener("keydown", (e) => {
        if (e.key === "ArrowLeft") { at(focusIdx - 1); e.preventDefault(); }
        if (e.key === "ArrowRight") { at(focusIdx + 1); e.preventDefault(); }
      });
      if (opts.endLabels) {
        for (const s of opts.series) {
          const v = s.values[n - 1];
          if (v === null) continue;
          svgEl("text", { x: xs(n - 1) + 6, y: ys(v) + 4, class: "val" }, svg).textContent = s.endLabel || s.name;
        }
      }
    }
    draw();
    return draw;
  }

  // ---------- horizontal bar chart ----------
  // rows: [{label, value, colorVar, tip: [{name, value}]}]
  function barChart(host, rows, opts) {
    const card = host.closest(".card");
    const tip = tooltip(card);
    function draw() {
      host.querySelectorAll("svg").forEach((s) => s.remove());
      const W = Math.max(host.clientWidth, 280);
      // on a narrow screen each label sits on its own line above its bar, so long names are not cut off
      const stacked = W < 480;
      const band = stacked ? 44 : 32, bar = 18, lift = stacked ? 20 : 0;
      const labelW = stacked ? 0 : Math.min(opts.labelWidth || 200, W * 0.45);
      const maxChars = Math.max(12, Math.floor((stacked ? W - 8 : labelW - 8) / 6.6));
      const m = { t: 4, r: 64, b: 4, l: labelW };
      const H = m.t + m.b + band * rows.length;
      const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img", "aria-label": opts.label });
      host.appendChild(svg);
      const max = opts.max || niceMax(Math.max(...rows.map((r) => r.value)));
      const xs = (v) => m.l + (v / max) * (W - m.l - m.r);
      if (!stacked) svgEl("line", { x1: m.l, x2: m.l, y1: m.t, y2: H - m.b, stroke: css("--axis"), "stroke-width": 1 }, svg);
      rows.forEach((r, i) => {
        const y = stacked ? m.t + i * band + lift : m.t + i * band + (band - bar) / 2;
        const x1 = xs(Math.max(r.value, 0)), w = Math.max(x1 - m.l, 0), rr = Math.min(4, w);
        const label = stacked
          ? svgEl("text", { x: 0, y: y - 6, class: "cat" }, svg)
          : svgEl("text", { x: m.l - 8, y: y + bar / 2 + 4, "text-anchor": "end", class: "cat" }, svg);
        label.textContent = r.label.length > maxChars ? r.label.slice(0, maxChars - 1) + "…" : r.label;
        // square at the baseline, 4px rounded at the data end
        const d = `M${m.l},${y}H${m.l + w - rr}Q${m.l + w},${y} ${m.l + w},${y + rr}V${y + bar - rr}Q${m.l + w},${y + bar} ${m.l + w - rr},${y + bar}H${m.l}Z`;
        svgEl("path", { d, fill: css(r.colorVar || "--series-1") }, svg);
        svgEl("text", { x: x1 + 6, y: y + bar / 2 + 4, class: "val" }, svg).textContent = opts.fmt(r.value);
        const hit = svgEl("rect", { x: 0, y: m.t + i * band, width: W, height: band, fill: "transparent", tabindex: 0, class: "bar",
          "aria-label": `${r.label}: ${opts.fmt(r.value)}` }, svg);
        const show = (py) => {
          const box = svg.getBoundingClientRect(), cb = card.getBoundingClientRect();
          tip.show(box.left - cb.left + (x1 / W) * box.width, py ?? box.top - cb.top + ((y + bar) / H) * box.height,
                   r.label, [{ name: opts.valueName, value: opts.fmt(r.value) }].concat(r.tip || []));
        };
        hit.addEventListener("pointermove", (e) => show(e.clientY - card.getBoundingClientRect().top));
        hit.addEventListener("pointerleave", () => tip.hide());
        hit.addEventListener("focus", () => show());
        hit.addEventListener("blur", () => tip.hide());
      });
    }
    draw();
    return draw;
  }

  // ---------- gap chart: two estimates per row around a zero line, the first with a range ----------
  // rows: [{label, a, lo, hi, b, tip}]; opts: {label, fmt, names: [a, b]}
  function gapChart(host, rows, opts) {
    const card = host.closest(".card");
    const tip = tooltip(card);
    function draw() {
      host.querySelectorAll("svg").forEach((s) => s.remove());
      const W = Math.max(host.clientWidth, 280);
      const band = 40, bar = 12, gap = 2;
      const m = { t: 4, r: 48, b: 22, l: 44 };
      const H = m.t + m.b + band * rows.length;
      const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img", "aria-label": opts.label });
      host.appendChild(svg);
      const lo = Math.floor(Math.min(0, ...rows.map((r) => Math.min(r.lo ?? r.a, r.b))) * 4) / 4;
      const hi = Math.ceil(Math.max(0, ...rows.map((r) => Math.max(r.hi ?? r.a, r.b))) * 4) / 4;
      const xs = (v) => m.l + ((v - lo) / (hi - lo)) * (W - m.l - m.r);
      for (let v = lo; v <= hi + 1e-9; v += 0.25) {
        const x = xs(v);
        svgEl("line", { x1: x, x2: x, y1: m.t, y2: H - m.b, stroke: Math.abs(v) < 1e-9 ? css("--axis") : css("--grid"), "stroke-width": 1 }, svg);
        const t = svgEl("text", { x, y: H - 6, "text-anchor": "middle", class: "tick" }, svg);
        t.textContent = (v > 0 ? "+" : "") + num(v, 2);
      }
      const x0 = xs(0);
      const barPath = (y, v) => {
        const x1 = xs(v), w = Math.abs(x1 - x0), rr = Math.min(4, w), dir = v >= 0 ? 1 : -1;
        if (w < 0.5) return `M${x0},${y}H${x0 + dir}V${y + bar}H${x0}Z`;
        return `M${x0},${y}H${x1 - dir * rr}Q${x1},${y} ${x1},${y + rr}V${y + bar - rr}Q${x1},${y + bar} ${x1 - dir * rr},${y + bar}H${x0}Z`;
      };
      rows.forEach((r, i) => {
        const top = m.t + i * band, ya = top + (band - 2 * bar - gap) / 2, yb = ya + bar + gap;
        svgEl("text", { x: m.l - 8, y: top + band / 2 + 4, "text-anchor": "end", class: "cat" }, svg).textContent = r.label;
        if (r.a != null) {
          svgEl("path", { d: barPath(ya, r.a), fill: css("--series-1") }, svg);
          if (r.lo != null) {
            const ym = ya + bar / 2;
            svgEl("line", { x1: xs(r.lo), x2: xs(r.hi), y1: ym, y2: ym, stroke: css("--text-primary"), "stroke-width": 1.5 }, svg);
            [r.lo, r.hi].forEach((v) => svgEl("line", { x1: xs(v), x2: xs(v), y1: ym - 4, y2: ym + 4, stroke: css("--text-primary"), "stroke-width": 1.5 }, svg));
          }
          const sign = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + opts.fmt(Math.abs(v));
          // value beyond the end of the whisker, on whichever side of zero the bar sits
          if (r.a >= 0) svgEl("text", { x: Math.max(xs(r.a), xs(r.hi ?? r.a)) + 6, y: ya + bar - 2, class: "val" }, svg).textContent = sign(r.a);
          else svgEl("text", { x: Math.min(xs(r.a), xs(r.lo ?? r.a)) - 6, y: ya + bar - 2, "text-anchor": "end", class: "val" }, svg).textContent = sign(r.a);
        }
        if (r.b != null) {
          svgEl("path", { d: barPath(yb, r.b), fill: css("--series-2") }, svg);
          const xb = xs(r.b);
          svgEl("text", { x: r.b >= 0 ? xb + 6 : xb - 6, y: yb + bar - 2, "text-anchor": r.b >= 0 ? "start" : "end", class: "val" }, svg)
            .textContent = (r.b > 0 ? "+" : r.b < 0 ? "−" : "") + opts.fmt(Math.abs(r.b));
        }
        const hit = svgEl("rect", { x: 0, y: top, width: W, height: band, fill: "transparent", tabindex: 0, class: "bar",
          "aria-label": `${r.label}: ${opts.names[0]} ${r.a == null ? "n/a" : opts.fmt(r.a)}, ${opts.names[1]} ${opts.fmt(r.b)}` }, svg);
        const show = (py) => {
          const box = svg.getBoundingClientRect(), cb = card.getBoundingClientRect();
          const rowsTip = [];
          if (r.a != null) rowsTip.push({ name: opts.names[0], value: opts.fmt(r.a), color: css("--series-1") },
            { name: "90% interval", value: `${opts.fmt(r.lo)} to ${opts.fmt(r.hi)}` });
          rowsTip.push({ name: opts.names[1], value: opts.fmt(r.b), color: css("--series-2") });
          tip.show(box.left - cb.left + (xs(Math.max(r.b, r.a ?? 0)) / W) * box.width,
                   py ?? box.top - cb.top + ((top + band) / H) * box.height, r.label, rowsTip.concat(r.tip || []));
        };
        hit.addEventListener("pointermove", (e) => show(e.clientY - card.getBoundingClientRect().top));
        hit.addEventListener("pointerleave", () => tip.hide());
        hit.addEventListener("focus", () => show());
        hit.addEventListener("blur", () => tip.hide());
      });
    }
    draw();
    return draw;
  }

  const redraws = [];
  function render() {
    redraws.length = 0;
    document.querySelectorAll("#calls-tiles, #calls-line, #calls-bars, #demand-tiles, #risk-tiles, #energy-tiles, #demand-line, " +
      "#demand-bars, #risk-curve, #risk-bars, #risk-paper, #energy-bars, #energy-ontario, #network-tiles, #network-curve")
      .forEach((n) => (n.textContent = ""));
    document.querySelectorAll(".card .tip").forEach((n) => n.remove());

    // ---------- calls ----------
    const cl = D.calls;
    const cModel = cl.methods.find((m) => m.method === "Gradient boosting");
    const cBest = cl.methods.filter((m) => m.method !== "Gradient boosting").reduce((a, b) => (a.wape < b.wape ? a : b));
    const cy = cl.yearly, cFirst = cy[0], cLast = cy[cy.length - 1];
    const ratio = cy.filter((r) => r.phone_requests_per_call != null);
    tile(document.getElementById("calls-tiles"), "Daily error, next day", pct(cModel.wape, 1), `vs ${pct(cBest.wape, 1)} for the best simple baseline`);
    tile(document.getElementById("calls-tiles"), "Weekly error", pct(cl.weekly_wape, 1), `80% range covers ${pct(cl.coverage, 0)} of days`);
    tile(document.getElementById("calls-tiles"), "Answered within 30 s", `${pct(cFirst.service_level, 0)} → ${pct(cLast.service_level, 0)}`, `${cFirst.year} to ${cLast.year}; target 80%`);
    if (ratio.length > 1) tile(document.getElementById("calls-tiles"), "Requests logged per call", `${num(ratio[0].phone_requests_per_call, 2)} → ${num(ratio[ratio.length - 1].phone_requests_per_call, 2)}`, "Logged requests undercount the phone workload");

    const cLine = document.getElementById("calls-line");
    legend(cLine, [{ name: "Actual", color: css("--series-1") }, { name: "Forecast", color: css("--series-2") }]);
    redraws.push(lineChart(cLine, {
      label: "Calls per week, actual and forecast",
      x: cl.weekly.map((w) => w.week), series: [
        { name: "Actual", colorVar: "--series-1", values: cl.weekly.map((w) => w.actual) },
        { name: "Forecast", colorVar: "--series-2", values: cl.weekly.map((w) => w.forecast) },
      ],
      yFmt: compact, tipFmt: (v) => num(v), tipTitle: (x) => "Week of " + x,
      xFmt: monthLabel, xTicks: (n, W) => { const k = W < 480 ? 3 : 5; return [...Array(k).keys()].map((j) => Math.round((j * (n - 1)) / (k - 1))); },
    }));
    tableView(cLine, "Table view", [{ key: "week", label: "Week of" }, { key: "actual", label: "Actual", fmt: (v) => num(v) },
      { key: "forecast", label: "Forecast", fmt: (v) => num(v) }], cl.weekly);

    const cBars = document.getElementById("calls-bars");
    const staffed = cy.filter((r) => r.gap != null);
    legend(cBars, [{ name: "Simulation, 90% interval", color: css("--series-1"), kind: "rect" }, { name: "Erlang C", color: css("--series-2"), kind: "rect" }]);
    redraws.push(gapChart(cBars, staffed.map((r) => ({
      label: String(r.year), a: r.sim_gap, lo: r.sim_lo, hi: r.sim_hi, b: r.gap,
      tip: [{ name: "answered within 30 s", value: pct(r.service_level, 1) }, { name: "avg speed of answer", value: num(r.answer_s) + " s" }],
    })), { label: "Agents short of the 80/30 target by year: simulation and Erlang C", fmt: (v) => num(v, 2), names: ["simulation", "Erlang C"] }));
    tableView(cBars, "Table view", [{ key: "year", label: "Year" }, { key: "calls", label: "Calls", fmt: (v) => num(v) },
      { key: "handle_s", label: "Handle (s)", fmt: (v) => num(v) }, { key: "answer_s", label: "Answer (s)", fmt: (v) => num(v) },
      { key: "service_level", label: "Within 30 s", fmt: (v) => pct(v, 1) }, { key: "abandoned", label: "Abandoned", fmt: (v) => pct(v, 1) },
      { key: "implied", label: "Implied agents", fmt: (v) => (v == null ? "" : num(v, 1)) },
      { key: "needed", label: "Needed", fmt: (v) => (v == null ? "" : num(v, 1)) },
      { key: "sim_gap", label: "Short, simulation", fmt: (v) => (v == null ? "" : num(v, 2)) },
      { key: "gap", label: "Short, Erlang C", fmt: (v) => (v == null ? "" : num(v, 2)) }], cy);

    // ---------- demand ----------
    const dm = D.demand;
    const model = dm.methods.find((m) => m.method === "Gradient boosting");
    const best = dm.methods.filter((m) => m.method !== "Gradient boosting").reduce((a, b) => (a.wape < b.wape ? a : b));
    tile(document.getElementById("demand-tiles"), "Daily error, next day", pct(model.wape, 1), `vs ${pct(best.wape, 1)} for the best simple baseline`);
    tile(document.getElementById("demand-tiles"), "Weekly error", pct(dm.weekly_wape, 1), "Weekly totals of next-day forecasts");
    tile(document.getElementById("demand-tiles"), "80% range covers", pct(dm.coverage, 0) + " of days", "Calibrated on the model's own recent errors");
    tile(document.getElementById("demand-tiles"), "Days tested", num(dm.days), `${dm.start} to ${dm.end}`);

    const lineHost = document.getElementById("demand-line");
    legend(lineHost, [{ name: "Actual", color: css("--series-1") }, { name: "Forecast", color: css("--series-2") }]);
    redraws.push(lineChart(lineHost, {
      label: "Requests per week, actual and forecast",
      x: dm.weekly.map((w) => w.week), series: [
        { name: "Actual", colorVar: "--series-1", values: dm.weekly.map((w) => w.actual) },
        { name: "Forecast", colorVar: "--series-2", values: dm.weekly.map((w) => w.forecast) },
      ],
      yFmt: compact, tipFmt: (v) => num(v), tipTitle: (x) => "Week of " + x,
      xFmt: monthLabel, xTicks: (n, W) => { const k = W < 480 ? 3 : 5; return [...Array(k).keys()].map((j) => Math.round((j * (n - 1)) / (k - 1))); },
    }));
    tableView(lineHost, "Table view", [{ key: "week", label: "Week of" }, { key: "actual", label: "Actual", fmt: (v) => num(v) },
      { key: "forecast", label: "Forecast", fmt: (v) => num(v) }], dm.weekly);

    const barHost = document.getElementById("demand-bars");
    redraws.push(barChart(barHost, dm.methods.map((m) => ({
      label: m.method, value: m.wape, colorVar: m.method === "Gradient boosting" ? "--series-1" : "--axis",
      tip: [{ name: "mean absolute error", value: num(m.mae, 1) }, { name: "bias", value: (m.bias >= 0 ? "+" : "") + pct(m.bias, 1) }],
    })), { label: "Daily forecast error by method", fmt: (v) => pct(v, 1), valueName: "WAPE", labelWidth: 190 }));
    tableView(barHost, "Table view", [{ key: "method", label: "Method" }, { key: "wape", label: "WAPE", fmt: (v) => pct(v, 1) },
      { key: "mae", label: "MAE", fmt: (v) => num(v, 1) }, { key: "bias", label: "Bias", fmt: (v) => pct(v, 1) }], dm.methods);

    // ---------- risk ----------
    const rk = D.risk;
    const top = rk.top10;
    tile(document.getElementById("risk-tiles"), "Breaks in the riskiest 10% of km", pct(top["Gradient boosting"], 0), "Gradient boosting, 2024–26 breaks");
    tile(document.getElementById("risk-tiles"), "Ranking by past breaks", pct(top["Past breaks"], 0), "The simple rule to beat");
    tile(document.getElementById("risk-tiles"), "Ranking by pipe age", pct(top["Pipe age"], 0), "Random ranking would catch about 10%");

    const curveHost = document.getElementById("risk-curve");
    const colors = ["--series-1", "--series-2", "--series-3", "--series-4"];
    const share = rk.curve.share;
    const cut = share.findIndex((s) => s > 0.5);  // show the first half of the network: where budgets are spent
    const keep = (arr) => arr.slice(0, cut === -1 ? arr.length : cut);
    legend(curveHost, rk.curve.series.map((s, i) => ({ name: s.name, color: css(colors[i]) })).concat([{ name: "Random", kind: "dash" }]));
    redraws.push(lineChart(curveHost, {
      label: "Share of breaks caught against share of network length renewed",
      x: keep(share), series: rk.curve.series.map((s, i) => ({ name: s.name, colorVar: colors[i], values: keep(s.values) })),
      ref: { name: "Random", values: keep(share) }, yMax: 1, yFmt: (v) => pct(v), tipFmt: (v) => pct(v, 0),
      tipTitle: (x) => `Riskiest ${pct(x, 0)} of network length`, xFmt: (x) => pct(x, 0),
      xTicks: (n) => [0, Math.round((n - 1) * 0.2), Math.round((n - 1) * 0.4), Math.round((n - 1) * 0.6), Math.round((n - 1) * 0.8), n - 1],
    }));
    tableView(curveHost, "Table view", [{ key: "share", label: "Network length", fmt: (v) => pct(v, 0) }]
      .concat(rk.curve.series.map((s) => ({ key: s.key, label: s.name, fmt: (v) => pct(v, 1) }))),
      share.map((s, i) => Object.assign({ share: s }, Object.fromEntries(rk.curve.series.map((x) => [x.key, x.values[i]])))).filter((_, i) => i % 5 === 0));

    const segHost = document.getElementById("risk-bars");
    redraws.push(barChart(segHost, rk.segments.map((s) => ({
      label: !s.street ? "Segment " + s.segment
        : rk.segments.filter((o) => o.street === s.street).length > 1 ? `${s.street} (${s.segment})` : s.street,
      value: s.per_km,
      tip: [{ name: "segment", value: s.segment }, { name: "metres", value: num(s.length_m) }, { name: "material", value: s.material },
            { name: "past breaks", value: num(s.breaks_all) }, { name: "expected next 3 years", value: num(s.expected, 2) }],
    })), { label: "Riskiest road segments by expected breaks per km", fmt: (v) => num(v, 1), valueName: "breaks per km, 3 years", labelWidth: 150 }));
    tableView(segHost, "Table view", [{ key: "segment", label: "Segment" }, { key: "street", label: "Street" }, { key: "length_m", label: "m", fmt: (v) => num(v) },
      { key: "material", label: "Material" }, { key: "oldest", label: "Oldest", fmt: (v) => (v ? String(Math.round(v)) : "") },
      { key: "breaks_all", label: "Past breaks", fmt: (v) => num(v) }, { key: "expected", label: "Expected, 3 y", fmt: (v) => num(v, 2) },
      { key: "per_km", label: "Per km", fmt: (v) => num(v, 1) }], rk.segments);

    const paperHost = document.getElementById("risk-paper");
    redraws.push(barChart(paperHost, rk.paper.map((r) => ({
      label: r.method, value: r.auc_pr, colorVar: r.method === "Gradient boosting" ? "--series-1" : "--axis",
      tip: [{ name: "ROC AUC", value: num(r.roc_auc, 3) }, { name: "× random", value: num(r.lift, 1) }],
    })), { label: "Per-pipe AUC-PR on the published split", fmt: (v) => num(v, 2), valueName: "AUC-PR", labelWidth: 190 }));
    tableView(paperHost, "Table view", [{ key: "method", label: "Ranking" }, { key: "auc_pr", label: "AUC-PR", fmt: (v) => num(v, 3) },
      { key: "roc_auc", label: "ROC AUC", fmt: (v) => num(v, 3) }, { key: "lift", label: "× random", fmt: (v) => num(v, 1) }], rk.paper);

    // ---------- network ----------
    const nw = D.network;
    const netSection = document.getElementById("network");
    if (!nw) {
      if (netSection) netSection.hidden = true;
    } else {
      const nt = document.getElementById("network-tiles");
      tile(nt, "Segments crews can shut off", num(nw.segments), `A median break shuts off ${num(nw.median_customers)} customers`);
      tile(nt, "Chance a year misses the target", pct(nw.none, 0) + " with no renewal",
        `${pct(nw.at_ref.oldest, 0)} oldest-first, ${pct(nw.at_ref.likelihood, 0)} by the break model, at $${nw.reference_budget}M a year`);
      tile(nt, "Valves to exercise first", num(nw.valves_100), "Each would add 100+ customers to an outage if it stuck");
      const ncHost = document.getElementById("network-curve");
      const ncColors = ["--series-1", "--series-2", "--series-3", "--series-4"];
      legend(ncHost, nw.series.map((s, i) => ({ name: s.name, color: css(ncColors[i]) })));
      redraws.push(lineChart(ncHost, {
        label: "Chance a year misses the breaks target, by renewal budget and rule",
        x: nw.budgets, xNumeric: true, series: nw.series.map((s, i) => ({ name: s.name, colorVar: ncColors[i], values: s.values })),
        yFmt: (v) => pct(v), tipFmt: (v) => pct(v, 0), tipTitle: (x) => `$${x}M a year`, xFmt: (x) => `$${x}M`,
        xTicks: (n) => [...Array(n).keys()].filter((i) => nw.budgets[i] % 4 === 0 || i === n - 1),
      }));
      tableView(ncHost, "Table view", [{ key: "budget", label: "Budget", fmt: (v) => `$${v}M` }]
        .concat(nw.series.map((s) => ({ key: s.key, label: s.name, fmt: (v) => pct(v, 0) })))
        .concat(nw.series.map((s) => ({ key: s.key + "_b", label: s.name + ", breaks over 20 y", fmt: (v) => num(v) }))),
        nw.budgets.map((b, i) => Object.assign({ budget: b }, Object.fromEntries(nw.series.map((s) => [s.key, s.values[i]])),
          Object.fromEntries(nw.series.map((s) => [s.key + "_b", s.breaks[i]])))));
    }

    // ---------- energy ----------
    const en = D.energy;
    tile(document.getElementById("energy-tiles"), "Energy above peer medians", num(en.excess_total) + " GJ/yr", `${pct(en.excess_share, 0)} of the ranked buildings' energy`);
    const yrs = en.by_year;
    const y0 = yrs.find((r) => r.year === 2022), y1 = yrs[yrs.length - 1];
    if (y0 && y1) tile(document.getElementById("energy-tiles"), "City buildings, weather-normalized", num(y1.normalized) + " GJ", `${y1.year}, vs ${num(y0.normalized)} GJ in 2022`);
    tile(document.getElementById("energy-tiles"), "Above the regional median", pct(en.ontario_share_above, 0) + " of facilities", `${num(en.ontario_excess)} GJ/yr above southwestern Ontario peers`);
    const onHost = document.getElementById("energy-ontario");
    redraws.push(barChart(onHost, en.ontario_top.map((f) => ({
      label: f.facility, value: f.excess_gj,
      tip: [{ name: "group", value: f.group }, { name: "GJ/m²", value: num(f.eui, 2) }, { name: "regional median", value: num(f.regional_median, 2) },
            { name: "percentile in region", value: pct(f.regional_percentile, 0) }],
    })), { label: "Facilities furthest above the southwestern Ontario median", fmt: (v) => num(v), valueName: "GJ/yr above regional median", labelWidth: 260 }));
    tableView(onHost, "Table view", [{ key: "facility", label: "Facility" }, { key: "group", label: "Group" }, { key: "eui", label: "GJ/m²", fmt: (v) => num(v, 2) },
      { key: "regional_median", label: "Regional median", fmt: (v) => num(v, 2) }, { key: "regional_percentile", label: "Percentile", fmt: (v) => pct(v, 0) },
      { key: "excess_gj", label: "GJ/yr above", fmt: (v) => num(v) }], en.ontario_top);
    const enHost = document.getElementById("energy-bars");
    redraws.push(barChart(enHost, en.top.map((f) => ({
      label: f.facility, value: f.excess_gj,
      tip: [{ name: "group", value: f.group }, { name: "GJ/m²", value: num(f.eui, 2) }, { name: "× peer median", value: num(f.ratio_to_peers, 2) }],
    })), { label: "Facilities with the most energy above their peer median", fmt: (v) => num(v), valueName: "GJ/yr above peers", labelWidth: 260 }));
    tableView(enHost, "Table view", [{ key: "facility", label: "Facility" }, { key: "group", label: "Group" }, { key: "eui", label: "GJ/m²", fmt: (v) => num(v, 2) },
      { key: "peer_median_eui", label: "Peer median", fmt: (v) => num(v, 2) }, { key: "ratio_to_peers", label: "× peers", fmt: (v) => num(v, 2) },
      { key: "excess_gj", label: "GJ/yr above", fmt: (v) => num(v) }], en.top);

    document.getElementById("generated").textContent = "Data built " + D.generated + " by kops site.";
  }

  // ---------- theme toggle ----------
  const btn = document.getElementById("theme");
  const modes = ["auto", "light", "dark"];
  let mode = localStorage.getItem("kops-theme") || "auto";
  function applyTheme() {
    if (mode === "auto") document.documentElement.removeAttribute("data-theme");
    else document.documentElement.setAttribute("data-theme", mode);
    btn.textContent = "Theme: " + mode;
  }
  btn.addEventListener("click", () => {
    mode = modes[(modes.indexOf(mode) + 1) % modes.length];
    localStorage.setItem("kops-theme", mode);
    applyTheme(); render();
  });
  applyTheme();
  render();
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", render);
  let t;
  window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => redraws.forEach((f) => f()), 120); });
})();

// Insurance market explorer: reads data/explorer.json (built by `python -m lifedata.explorer`).
// The same page serves every country repository; tabs that the data cannot fill are hidden.
const $ = id => document.getElementById(id), NS = "http://www.w3.org/2000/svg";
let D, V = new Map(), ROOT, tab = "overview";
const css = v => getComputedStyle(ROOT).getPropertyValue(v).trim(), SER = n => css(`--series-${n}`);
function el(t, a, p) { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); p && p.appendChild(e); return e }
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (v, d = 1) => v == null || !isFinite(v) ? "n/a" : v.toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: d });
const pct = (v, d = 1) => v == null || !isFinite(v) ? "n/a" : (v * 100).toFixed(d) + "%";
function tip(e, h) { const t = $("tip"); t.innerHTML = h; t.style.display = "block"; t.style.left = Math.min(e.clientX + 12, innerWidth - 330) + "px"; t.style.top = (e.clientY + 12) + "px" }
const untip = () => $("tip").style.display = "none";
const table = (h, rows, hl) => `<table><tr>${h.map(x => `<th>${x}</th>`).join("")}</tr>${rows.map((r, i) => `<tr${hl && hl[i] ? ' class="hl"' : ""}>${r.map(x => `<td>${x ?? ""}</td>`).join("")}</tr>`).join("")}</table>`;
function ticks(lo, hi, n = 5) { if (hi <= lo) hi = lo + 1; const s = (hi - lo) / n, p = 10 ** Math.floor(Math.log10(s)), st = [1, 2, 2.5, 5, 10].map(k => k * p).find(k => k >= s); const o = []; let v = Math.floor(lo / st) * st; do { o.push(+v.toFixed(10)); v += st } while (o.at(-1) < hi - 1e-9); return o }

// ---------- data ----------
const TOTAL = { life: "total", non_life: "nl_total", reinsurance: "re_total", medical_aid: "medical_aid", all: "all_classes" };
const key = (g, c, p, l, m) => `${g}|${c}|${p}|${l}|${m}`;
const val = (g, c, p, l, m) => V.get(key(g, c, p, l, m)) ?? null;
const seg = () => $("seg").value, per = () => $("per").value, cmp = () => $("cmp").value, TL = g => TOTAL[g];
const cname = c => D.company_info[c]?.name ?? c;
const short = c => cname(c).replace(/\s*\(.*?\)/g, "").replace(/\b(Life |General )?(Assurance|Insurance|Seguros|Companhia de Seguros)( Company)?( Limited| Ltd| S\.?A\.?| Plc)?\.?$/i, "").trim() || cname(c);
const insurers = g => D.companies.filter(c => c !== "_market" && D.company_info[c].segments.includes(g));
// Market value: the printed total where there is one, else the sum of insurers.
function mkt(g, p, l, m) { const v = val(g, "_market", p, l, m); if (v != null) return v; let t = null; for (const c of insurers(g)) { const x = val(g, c, p, l, m); if (x != null) t = (t || 0) + x } return t }
const get = (g, c, p, l, m) => c ? val(g, c, p, l, m) : mkt(g, p, l, m);
function nep(g, c, p, l) { return get(g, c, p, l, "net_earned_premium") ?? get(g, c, p, l, "net_premium") }
function costs(g, c, p, l) { const a = get(g, c, p, l, "acquisition_costs") ?? get(g, c, p, l, "commission"), b = get(g, c, p, l, "management_expenses"); return a == null || b == null ? null : a + b }
function ratio(g, c, p, l = TL(g), r = $("rat").value) {
  const cl = get(g, c, p, l, "claims"), d = nep(g, c, p, l);
  if (r === "glr") { const gc = get(g, c, p, l, "gross_claims"), gp = get(g, c, p, l, "gross_premium"); return gc != null && gp > 0 ? gc / gp : null }
  if (r === "ces") { const x = get(g, c, p, l, "ceded_premium"), gp = get(g, c, p, l, "gross_premium"); return x != null && gp > 0 ? x / gp : null }
  if (r === "np") { const x = get(g, c, p, l, "profit_after_tax"), gp = get(g, c, p, l, "gross_premium"); return x != null && gp > 0 ? x / gp : null }
  if (r === "lr") return cl != null && d > 0 ? cl / d : null;
  if (r === "rlr") { const n = get(g, c, p, l, "net_premium"); return cl != null && n > 0 ? cl / n : null }
  if (r === "xr") { const x = costs(g, c, p, l); return x != null && d > 0 ? x / d : null }
  if (r === "cr") { const x = costs(g, c, p, l); return x != null && cl != null && d > 0 ? (cl + x) / d : null }
  if (r === "pm") { const pb = get(g, c, p, l, "profit_before_tax"), gw = get(g, c, p, l, "gross_premium") ?? get(g, c, p, l, "insurance_revenue"); return pb != null && gw > 0 ? pb / gw : null }
}
const RN = { glr: "Gross loss ratio", ces: "Cession rate", np: "Net margin", lr: "Loss ratio", rlr: "Risk loss ratio", xr: "Expense ratio", cr: "Combined ratio", pm: "Profit margin" };
const AN = () => { const a = D.periods.filter(p => !p.includes("Q")); return a.length ? a : D.periods };  // charts over time use full years only
const has = r => D.segments.some(s => D.periods.some(p => ratio(s, null, p, TL(s), r) != null || insurers(s).some(c => ratio(s, c, p, TL(s), r) != null)));
const gwp = (g, c, p, l = TL(g)) => get(g, c, p, l, "gross_premium");
const prem = (g, c, p) => gwp(g, c, p) ?? get(g, c, p, TL(g), "insurance_revenue");
function scale() { const mx = Math.max(...D.periods.map(p => Math.abs(mkt(seg(), p, TL(seg()), "gross_premium") || 0))); return mx > 50000 ? [1000, `${D.currency} bn`] : [1, `${D.currency} m`] }
const money = v => { const [d] = scale(); return v == null ? null : v / d };
const plabel = p => p && p.includes("Q") ? (p.endsWith("Q2") ? `H1 ${p.slice(0, 4)}` : `${p.slice(0, 4)} to Q${p.slice(-1)}`) : p;
function linesOf(g) { const t = TL(g), x = D.detail_lines || []; return D.lines.filter(l => l !== t && !x.includes(l) && D.periods.some(p => mkt(g, p, l, "gross_premium") > 0)) }
const hasCos = g => insurers(g).some(c => D.periods.some(p => val(g, c, p, TL(g), "gross_premium") > 0 || D.lines.some(l => val(g, c, p, l, "gross_premium") > 0)));

// ---------- charts ----------
function vbars(svg, pts, W, H, hi) {
  svg.innerHTML = ""; const L = 56, R = 10, T = 10, B = 28; if (!pts.length) return;
  const vs = pts.map(p => p[1]).filter(v => v != null); if (!vs.length) { el("text", { x: W / 2, y: H / 2, "text-anchor": "middle" }, svg).textContent = "Not published"; return }
  const lo = Math.min(0, ...vs), yt = ticks(lo, Math.max(...vs, 1), 4), bw = (W - L - R) / pts.length, y = v => H - B - (v - yt[0]) / (yt.at(-1) - yt[0]) * (H - T - B);
  yt.forEach(v => { el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: css("--grid") }, svg); el("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }, svg).textContent = fmt(v, Math.abs(v) < 10 && v % 1 ? 1 : 0) });
  pts.forEach(([lab, v, t], i) => { if (bw > 32 || i % 3 === (pts.length - 1) % 3) el("text", { x: L + i * bw + bw / 2, y: H - 10, "text-anchor": "middle" }, svg).textContent = lab; if (v == null) return;
    const y0 = y(Math.max(0, v)), h = Math.abs(y(v) - y(0));
    const b = el("rect", { x: L + i * bw + bw * .18, y: y0, width: bw * .64, height: Math.max(0, h), rx: 3, fill: i === hi ? SER(2) : SER(1) }, svg); b.onmousemove = e => tip(e, t); b.onmouseleave = untip });
}
function lineChart(svg, W, H, xs, series, yfmt) {
  svg.innerHTML = ""; const L = 50, R = 130, T = 12, B = 26, all = series.flatMap(s => s.v).filter(v => v != null && isFinite(v));
  if (!all.length) { el("text", { x: W / 2, y: H / 2, "text-anchor": "middle" }, svg).textContent = "Not published for this segment"; return }
  const yt = ticks(Math.min(0, ...all), Math.max(...all), 4), X = i => L + (xs.length < 2 ? (W - L - R) / 2 : i * (W - L - R) / (xs.length - 1)), Y = v => H - B - (v - yt[0]) / (yt.at(-1) - yt[0]) * (H - T - B);
  yt.forEach(v => { el("line", { x1: L, x2: W - R, y1: Y(v), y2: Y(v), stroke: css("--grid") }, svg); el("text", { x: L - 6, y: Y(v) + 4, "text-anchor": "end" }, svg).textContent = yfmt(v) });
  const every = Math.ceil(xs.length / 14); xs.forEach((x, i) => { if (i % every === 0 || i === xs.length - 1) el("text", { x: X(i), y: H - 8, "text-anchor": "middle" }, svg).textContent = x });
  const lab = [];
  series.forEach(s => { let d = "", pen = false; s.v.forEach((v, i) => { if (v == null || !isFinite(v)) { pen = false; return } d += (pen ? "L" : "M") + X(i) + " " + Y(v); pen = true });
    el("path", { d, fill: "none", stroke: s.c, "stroke-width": s.w || 2, "stroke-linejoin": "round", "stroke-opacity": s.dim ? .35 : 1 }, svg);
    s.v.forEach((v, i) => { if (v != null && isFinite(v)) el("circle", { cx: X(i), cy: Y(v), r: 3, fill: s.c, stroke: css("--surface-1"), "stroke-width": 1.5, "fill-opacity": s.dim ? .35 : 1 }, svg) });
    const li = s.v.map((v, i) => v != null && isFinite(v) ? i : -1).filter(i => i >= 0).at(-1); if (li != null) lab.push({ y: Y(s.v[li]), x: X(li), t: s.label || s.name }) });
  lab.sort((a, b) => a.y - b.y); for (let i = 1; i < lab.length; i++) if (lab[i].y - lab[i - 1].y < 12) lab[i].y = lab[i - 1].y + 12;
  const over = lab.length ? lab.at(-1).y - (H - B - 4) : 0; if (over > 0) { lab.forEach(l => l.y -= over); for (let i = lab.length - 2; i >= 0; i--) if (lab[i + 1].y - lab[i].y < 12) lab[i].y = lab[i + 1].y - 12 }
  lab.forEach(l => el("text", { x: W - R + 6, y: l.y + 4, style: `fill:${css("--text-primary")}` }, svg).textContent = l.t.slice(0, 22));
  const col = (W - L - R) / Math.max(xs.length - 1, 1), cross = el("line", { y1: T, y2: H - B, stroke: css("--text-muted"), visibility: "hidden" }, svg);
  xs.forEach((x, i) => { const r = el("rect", { x: X(i) - col / 2, y: T, width: col, height: H - T - B, fill: "transparent" }, svg);
    r.onmousemove = e => { cross.setAttribute("x1", X(i)); cross.setAttribute("x2", X(i)); cross.setAttribute("visibility", "visible"); tip(e, `<b>${x}</b><br>` + series.filter(s => s.v[i] != null && isFinite(s.v[i])).sort((a, b) => b.v[i] - a.v[i]).map(s => `<i class="sw" style="background:${s.c}"></i>${esc(s.name)}: ${yfmt(s.v[i])}`).join("<br>")) };
    r.onmouseleave = () => { cross.setAttribute("visibility", "hidden"); untip() } });
}
function hbars(svg, rows, labels, W) {
  svg.innerHTML = ""; const L = 220, R = 60, T = 8, rh = 34, H = T + rows.length * rh + 24, sel = $("ins").value; svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const vs = rows.flatMap(r => [r.a, r.b]).filter(v => v != null), xt = ticks(0, Math.max(...vs, 1), 4), x = v => L + v / xt.at(-1) * (W - L - R);
  xt.forEach(v => { el("line", { x1: x(v), x2: x(v), y1: T, y2: H - 22, stroke: css("--grid") }, svg); el("text", { x: x(v), y: H - 6, "text-anchor": "middle" }, svg).textContent = fmt(v, 0) });
  rows.forEach((r, i) => { const yy = T + i * rh, bh = (rh - 8) / 2, on = !sel || r.c === sel;
    el("text", { x: L - 8, y: yy + rh / 2 + 4, "text-anchor": "end", style: `fill:${css(on ? "--text-primary" : "--text-muted")};${sel && on ? "font-weight:700" : ""}` }, svg).textContent = `${i + 1}. ${short(r.c).slice(0, 32)}`;
    [[r.a, SER(1), 0, labels[0]], [r.b, SER(2), bh + 2, labels[1]]].forEach(([v, c, o, lb]) => { if (v == null) return; const b = el("rect", { x: L, y: yy + 2 + o, width: Math.max(1, x(v) - L), height: bh, rx: 2, fill: c, "fill-opacity": on ? 1 : .3 }, svg);
      b.onmousemove = e => tip(e, `<b>${esc(cname(r.c))}</b><br>${lb}: ${fmt(v)} ${scale()[1]}`); b.onmouseleave = untip; el("text", { x: x(v) + 4, y: yy + 2 + o + bh - 2, style: "font-size:10px" }, svg).textContent = fmt(v, v < 10 ? 1 : 0) }) });
}

// ---------- tabs ----------
function overview() {
  const g = seg(), p = per(), c = cmp(), sel = $("ins").value || null, [, u] = scale(), cos = insurers(g).filter(x => prem(g, x, p) > 0).sort((a, b) => prem(g, b, p) - prem(g, a, p));
  const gw = prem(g, sel, p), gc = prem(g, sel, c), tot = prem(g, null, p), usesRev = gwp(g, sel, p) == null && gw != null;
  const t = [[gw == null ? "n/a" : fmt(money(gw)) + " " + u.split(" ")[1], `${sel ? short(sel) + ": " : ""}${usesRev ? "insurance revenue" : "gross premium"}, ${D.currency}, ${plabel(p)}`], [pct(gc > 0 && gw != null ? gw / gc - 1 : null), `Growth on ${plabel(c)}`]];
  if (sel) { const rk = cos.indexOf(sel) + 1; t.push([rk ? `#${rk} · ${pct(gw / tot)}` : "n/a", "Rank and market share"]) }
  else if (cos.length) t.push([cos.length, "Insurers reporting"], [pct(cos.slice(0, 3).reduce((a, x) => a + prem(g, x, p), 0) / tot), "Top-3 share"]);
  t.push(...[has("lr") ? "lr" : "glr", has("cr") ? "cr" : "ces", has("pm") ? "pm" : "np"].map(r => [pct(ratio(g, sel, p, TL(g), r)), r === "pm" ? "Profit margin (before tax)" : RN[r]]));
  $("tiles").innerHTML = t.map(([b, s]) => `<div class="tile"><b>${b}</b><span>${esc(s)}</span></div>`).join("");
  const ifrs = AN().filter(q => gwp(g, sel, q) == null && get(g, sel, q, TL(g), "insurance_revenue") != null);
  $("mTitle").textContent = `${sel ? cname(sel) : D.segment_labels[g]}: gross premium by year`;
  vbars($("mChart"), AN().map(q => { const v = money(prem(g, sel, q)); return [q, v, `<b>${q}</b><br>${fmt(v)} ${u}${ifrs.includes(q) ? "<br>insurance revenue (IFRS 17)" : ""}`] }), 640, 300, AN().indexOf(p));
  $("mNote").textContent = `${u}.` + (ifrs.length ? ` ${ifrs.join(", ")}: no gross premium printed; insurance revenue under IFRS 17 is shown instead, which is not directly comparable.` : "");
  const defs = [["glr", 1], ["lr", 1], ["rlr", 3], ["xr", 2], ["cr", 7], ["pm", 4], ["ces", 5], ["np", 6]].filter(([r]) => !(r === "glr" && has("lr"))), series = defs.map(([r, n]) => ({ name: RN[r], c: SER(n), v: AN().map(q => ratio(g, sel, q, TL(g), r)) })).filter(s => s.v.some(v => v != null));
  $("rTitle").textContent = `${sel ? short(sel) : D.segment_labels[g]}: ratios by year`; $("rLegend").innerHTML = series.map(s => `<span><i class="sw" style="background:${s.c}"></i>${s.name}</span>`).join("");
  lineChart($("rChart"), 640, 300, AN(), series, v => pct(v, 0));
  $("rTable").innerHTML = table(["Year", ...series.map(s => s.name)], AN().map((q, i) => [q, ...series.map(s => pct(s.v[i]))]));
  if (cos.length) { $("topCard").hidden = false; const n = cos.slice(0, 12); if (sel && !n.includes(sel) && cos.includes(sel)) n.push(sel);
    const rows = n.map(x => ({ c: x, a: money(prem(g, x, p)), b: money(prem(g, x, c)) }));
    $("topTitle").textContent = "Top insurers by gross premium"; $("topLegend").innerHTML = `<span><i class="sw" style="background:${SER(1)}"></i>${plabel(p)}</span><span><i class="sw" style="background:${SER(2)}"></i>${plabel(c)}</span><span>${u}</span>`;
    hbars($("topChart"), rows, [plabel(p), plabel(c)], 960); $("topTable").innerHTML = table(["Insurer", plabel(p), plabel(c), "Growth", RN[$("rat").value]], rows.map(r => [esc(cname(r.c)), fmt(r.a), fmt(r.b), pct(r.b > 0 ? r.a / r.b - 1 : null), pct(ratio(g, r.c, p))]));
  } else { // no figures by insurer: compare the segments instead
    const segs = D.segments, sr = segs.map((s, i) => ({ name: D.segment_labels[s], c: SER(i + 1), v: AN().map(q => { const v = mkt(s, q, TL(s), "gross_premium"); return v == null ? null : v / scale()[0] }) })).filter(s => s.v.some(v => v != null));
    $("topTitle").textContent = "Gross premium by segment"; $("topLegend").innerHTML = sr.map(s => `<span><i class="sw" style="background:${s.c}"></i>${s.name}</span>`).join("") + `<span>${u}</span>`;
    lineChart($("topChart"), 960, 320, AN(), sr, v => fmt(v, 0)); $("topChart").setAttribute("viewBox", "0 0 960 320");
    $("topTable").innerHTML = table(["Year", ...sr.map(s => s.name)], AN().map((q, i) => [q, ...sr.map(s => fmt(s.v[i]))]));
  }
}
function lines() {
  const g = seg(), p = per(), ls = linesOf(g), svg = $("lChart"), [d, u] = scale(); svg.innerHTML = "";
  if (!ls.length) { el("text", { x: 480, y: 60, "text-anchor": "middle" }, svg).textContent = `The regulator prints no business-line split for ${D.segment_labels[g].toLowerCase()}`; $("lLegend").innerHTML = ""; $("lNote").textContent = ""; $("lHeat").innerHTML = ""; $("lMixCard").hidden = true; return }
  const size = l => D.periods.reduce((a, q) => a + (mkt(g, q, l, "gross_premium") || 0), 0), ord = ls.sort((a, b) => size(b) - size(a)), keep = ord.length > 8 ? ord.slice(0, 7) : ord, rest = ord.filter(l => !keep.includes(l));
  const groups = [...keep.map((l, i) => ({ n: D.line_labels[l], ls: [l], c: SER(i + 1) })), ...(rest.length ? [{ n: "Other lines", ls: rest, c: css("--other") }] : [])];
  $("lLegend").innerHTML = groups.map(x => `<span><i class="sw" style="background:${x.c}"></i>${esc(x.n)}</span>`).join("");
  const ys = AN().filter(q => ls.some(l => mkt(g, q, l, "gross_premium") > 0)), W = 960, H = 340, L = 56, R = 10, T = 10, B = 28;
  const data = ys.map(q => groups.map(x => x.ls.reduce((a, l) => a + (mkt(g, q, l, "gross_premium") || 0), 0) / d));
  const yt = ticks(0, Math.max(...data.map(r => r.reduce((a, b) => a + b, 0)), 1), 4), bw = (W - L - R) / ys.length, y = v => H - B - v / yt.at(-1) * (H - T - B);
  yt.forEach(v => { el("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: css("--grid") }, svg); el("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }, svg).textContent = fmt(v, 0) });
  ys.forEach((q, i) => { let acc = 0; const tot = data[i].reduce((a, b) => a + b, 0); el("text", { x: L + i * bw + bw / 2, y: H - 10, "text-anchor": "middle" }, svg).textContent = q;
    groups.forEach((x, k) => { const v = data[i][k]; if (!(v > 0)) return; const y0 = y(acc), y1 = y(acc + v); acc += v; const r = el("rect", { x: L + i * bw + bw * .18, y: y1, width: bw * .64, height: Math.max(0, y0 - y1 - 2), fill: x.c }, svg);
      r.onmousemove = e => tip(e, `<b>${q}</b><br>${esc(x.n)}: ${fmt(v)} ${u} (${pct(v / tot)})`); r.onmouseleave = untip }) });
  $("lNote").textContent = `${u}, market. Years with no line split printed are left out.`;
  const r = $("rat").value, cell = v => v == null ? "n/a" : `<span style="display:inline-block;min-width:4.5em;padding:1px 4px;border-radius:3px;background:color-mix(in srgb,var(--series-1) ${Math.round(Math.min(Math.max(v, 0), 1.5) / 1.5 * 55)}%,transparent)">${pct(v, 0)}</span>`;
  const lt = [...ord.flatMap(l => l === "nl_accident" || l === "group_life" ? [l, ...(D.detail_lines || []).filter(x => D.lines.includes(x) && x.startsWith("nl_") === (l === "nl_accident"))] : [l]), TL(g)].filter(l => D.periods.some(q => ratio(g, null, q, l, r) != null));
  $("lHeat").innerHTML = lt.length ? table(["Line", ...D.periods.map(plabel)], lt.map(l => [esc(D.line_labels[l]), ...D.periods.map(q => cell(ratio(g, null, q, l, r)))])) : `<p class="note">Not published for these lines.</p>`;
  const cos = insurers(g).filter(c => gwp(g, c, p) > 0).sort((a, b) => gwp(g, b, p) - gwp(g, a, p)), cols = ord.filter(l => mkt(g, p, l, "gross_premium") > 0);
  $("lMixCard").hidden = !(cos.length && cols.length && cos.some(c => cols.some(l => val(g, c, p, l, "gross_premium") > 0)));
  const mc = (v, t) => !(v > 0) || !t ? "" : `<span style="display:inline-block;min-width:3.8em;padding:1px 4px;border-radius:3px;background:color-mix(in srgb,var(--series-3) ${Math.round(Math.min(v / t, 1) * 55)}%,transparent)">${pct(v / t, 0)}</span>`;
  $("lMix").innerHTML = table(["Insurer", `Premium (${u})`, ...cols.map(l => esc(D.line_labels[l]))], cos.map(c => { const t = gwp(g, c, p); return [esc(cname(c)), fmt(money(t)), ...cols.map(l => mc(val(g, c, p, l, "gross_premium"), t))] }), cos.map(c => c === $("ins").value));
}
function share() {
  const g = seg(), p = per(), sel = $("ins").value, cos = insurers(g).filter(c => prem(g, c, p) > 0).sort((a, b) => prem(g, b, p) - prem(g, a, p));
  let top = cos.slice(0, 8); if (sel && !top.includes(sel) && cos.includes(sel)) top = [...top.slice(0, 7), sel];
  const Y = AN(), tot = Y.map(q => prem(g, null, q));
  const series = top.map((c, i) => ({ name: cname(c), label: short(c), c: SER(i + 1), w: c === sel ? 3 : 2, dim: sel && c !== sel, v: Y.map((q, j) => { const v = prem(g, c, q); return v != null && tot[j] ? v / tot[j] : null }) }));
  series.push({ name: "Other", c: css("--other"), v: Y.map((q, j) => tot[j] ? Math.max(0, 1 - top.reduce((a, c) => a + (prem(g, c, q) || 0), 0) / tot[j]) : null) });
  $("sLegend").innerHTML = series.map(s => `<span><i class="sw" style="background:${s.c}"></i>${esc(s.name)}</span>`).join("");
  lineChart($("sChart"), 960, 360, Y, series, v => pct(v, 0));
  const ids = insurers(g).filter(c => D.periods.some(q => prem(g, c, q) > 0)).sort((a, b) => (prem(g, b, p) || 0) - (prem(g, a, p) || 0));
  const T2 = D.periods, tt = T2.map(q => prem(g, null, q)), rk = T2.map(q => new Map(insurers(g).filter(c => prem(g, c, q) > 0).sort((a, b) => prem(g, b, q) - prem(g, a, q)).map((c, i) => [c, i + 1])));
  const cell = (c, j) => { const v = prem(g, c, T2[j]); if (!(v > 0) || !tt[j]) return ""; const s = v / tt[j]; return `<span style="display:inline-block;min-width:5.5em;padding:1px 4px;border-radius:3px;background:color-mix(in srgb,var(--series-1) ${Math.round(Math.min(s / .25, 1) * 55)}%,transparent)">${pct(s)} <small>#${rk[j].get(c)}</small></span>` };
  $("sTable").innerHTML = table(["Insurer", ...T2.map(plabel)], ids.map(c => [esc(cname(c)), ...T2.map((_, j) => cell(c, j))]), ids.map(c => c === sel));
}
function profile() {
  const c = $("pco").value; if (!c) return; const info = D.company_info[c], g = info.segments.includes(seg()) ? seg() : info.segments[0], p = per(), cc = cmp(), [, u] = scale();
  const cos = insurers(g).filter(x => prem(g, x, p) > 0).sort((a, b) => prem(g, b, p) - prem(g, a, p)), gw = prem(g, c, p), gc = prem(g, c, cc), rk = cos.indexOf(c) + 1;
  $("pTiles").innerHTML = [[gw == null ? "n/a" : fmt(money(gw)), `Gross premium, ${u}, ${plabel(p)}`], [pct(gc > 0 && gw != null ? gw / gc - 1 : null), `Growth on ${plabel(cc)}`], [rk ? `#${rk} of ${cos.length}` : "n/a", "Rank"], [pct(gw != null ? gw / prem(g, null, p) : null), "Market share"], ...[has("lr") ? "lr" : "glr", has("pm") ? "pm" : "np"].map(r => [pct(ratio(g, c, p, TL(g), r)), RN[r]])].map(([b, t]) => `<div class="tile"><b>${b}</b><span>${esc(t)}</span></div>`).join("");
  vbars($("pChart"), AN().map(q => { const v = money(prem(g, c, q)); return [q, v, `<b>${q}</b><br>${fmt(v)} ${u}`] }), 640, 260, AN().indexOf(p));
  const rs = ["glr", "lr", "rlr", "xr", "cr", "pm", "np"].filter(has), ml = has("lr") ? "lr" : "glr";
  $("pRat").innerHTML = table(["Year", ...rs.map(r => RN[r]), `Market ${RN[ml].toLowerCase()}`], D.periods.filter(q => prem(g, c, q) != null).map(q => [plabel(q), ...rs.map(r => pct(ratio(g, c, q, TL(g), r))), pct(ratio(g, null, q, TL(g), ml))]));
  const ls = linesOf(g).filter(l => val(g, c, p, l, "gross_premium") > 0), gt = gwp(g, c, p);
  $("pLines").innerHTML = ls.length ? table(["Line", `Premium (${u})`, "Share of insurer", "Share of market line", RN[$("rat").value]], ls.map(l => { const v = val(g, c, p, l, "gross_premium"); return [esc(D.line_labels[l]), fmt(money(v)), pct(gt ? v / gt : null), pct(v / mkt(g, p, l, "gross_premium")), pct(ratio(g, c, p, l))] })) : `<p class="note">No business-line split for this insurer in ${plabel(p)}.</p>`;
  $("pAbout").innerHTML = `<p class="note">${esc(info.name)}${info.group ? ` · Group: ${esc(info.group)}` : ""}${info.status ? ` · ${esc(info.status)}` : ""}</p>${info.notes ? `<p class="note">${esc(info.notes)}</p>` : ""}<p class="note">Segments: ${info.segments.map(s => D.segment_labels[s]).join(", ")}</p>`;
}
function income() {
  const g = seg(), sel = $("ins").value || null, [d, u] = scale(), ms = D.measures.filter(m => !/pct|policies|entities/.test(m) && D.periods.some(q => get(g, sel, q, TL(g), m) != null));
  $("iTitle").textContent = `${sel ? cname(sel) : D.segment_labels[g]}: income statement items`;
  $("iNote").textContent = `${u}, as printed by the regulator. Rows appear only where a figure is printed; from IFRS 17 (2023 in most markets) the regulator prints insurance revenue and service expenses instead of premium-based lines.`;
  $("iTable").innerHTML = ms.length ? table(["Item", ...D.periods.map(plabel)], ms.map(m => [esc(D.measure_labels[m]), ...D.periods.map(q => { const v = get(g, sel, q, TL(g), m); return v == null ? "" : fmt(v / d, d > 1 ? 1 : 0) })])) : `<p class="note">Nothing printed.</p>`;
}
function notes() {
  $("nCov").innerHTML = `<ul class="notes"><li>Source: <a href="${esc(D.regulator_url)}">${esc(D.regulator)}</a>. Years ${AN()[0]} to ${AN().at(-1)}. Segments: ${D.segments.map(s => D.segment_labels[s]).join(", ")}.</li>` +
    [...D.coverage, ...D.notes].map(n => `<li>${esc(n)}</li>`).join("") + `<li>Data built ${D.built}. Source files, extraction and checks are in the country's GitHub repository.</li></ul>`;
}
const DRAW = { overview, country, licensed: regInsurers, firms: regFirms, lines, share, profile, income, notes };

// ---------- controls ----------
function setup() {
  const g = seg(), cos = insurers(g).filter(c => D.periods.some(q => prem(g, c, q) > 0)), p = per(), cur = $("ins").value;
  const sorted = cos.sort((a, b) => (prem(g, b, p) || 0) - (prem(g, a, p) || 0)), opts = sorted.map(c => `<option value="${esc(c)}">${esc(cname(c))}</option>`).join("");
  $("ins").innerHTML = `<option value="">None</option>` + opts; $("ins").value = sorted.includes(cur) ? cur : "";
  const pc = $("pco").value; $("pco").innerHTML = opts; $("pco").value = sorted.includes(cur) ? cur : sorted.includes(pc) ? pc : (sorted.includes(D.highlight) ? D.highlight : sorted[0] || "");
  $("insL").hidden = !cos.length; const co = hasCos(g);
  document.querySelector('[data-tab="share"]').hidden = !co; document.querySelector('[data-tab="profile"]').hidden = !co; document.querySelector('[data-tab="lines"]').hidden = !linesOf(g).length;
  if (document.querySelector(`[data-tab="${tab}"]`).hidden) go("overview");
  const yrs = D.periods.filter(q => D.periods.length && (prem(g, null, q) != null || D.measures.some(m => mkt(g, q, TL(g), m) != null)));
  $("per").innerHTML = yrs.slice().reverse().map(q => `<option value="${q}">${plabel(q)}</option>`).join(""); $("per").value = yrs.includes(p) ? p : (yrs.filter(q => !q.includes("Q")).at(-1) || yrs.at(-1));
  const c = $("cmp").value, pp = per(); const like = yrs.filter(q => q < pp && q.slice(4) === pp.slice(4)); $("cmp").innerHTML = like.slice().reverse().map(q => `<option value="${q}">${plabel(q)}</option>`).join(""); $("cmp").value = like.includes(c) ? c : (like.at(-1) || "");
  document.querySelectorAll(".pname").forEach(e => e.textContent = plabel(per())); document.querySelectorAll(".rname").forEach(e => e.textContent = RN[$("rat").value]);
}
function go(t) { tab = t; document.querySelectorAll("#tabs button").forEach(b => b.setAttribute("aria-selected", b.dataset.tab === t)); document.querySelectorAll("section[id^=tab-]").forEach(s => s.hidden = s.id !== "tab-" + t) }
function render() { setup(); document.querySelector("#tabs + .bar").classList.toggle("pf", ["country", "licensed", "firms"].includes(tab)); DRAW[tab]() }
fetch("data/explorer.json").then(r => r.json()).then(d => {
  D = d; ROOT = document.querySelector(".viz-root");
  for (const [g, c, p, l, m, v] of d.rows) V.set(key(d.segments[g], d.companies[c], d.periods[p], d.lines[l], d.measures[m]), v);
  document.title = `${d.country} Insurance Explorer`; $("title").textContent = `${d.country} Insurance Explorer`;
  $("sub").textContent = `${d.segments.map(s => d.segment_labels[s]).join(", ")} business in ${d.country}, rebuilt from ${d.source_label || d.regulator + "'s published statistics"}, ${AN()[0]} to ${AN().at(-1)}. Amounts in ${d.currency}, as printed (unaudited).`;
  $("seg").innerHTML = d.segments.map(g => `<option value="${g}">${d.segment_labels[g]}</option>`).join("");
  $("per").innerHTML = d.periods.slice().reverse().map(q => `<option value="${q}">${plabel(q)}</option>`).join(""); $("per").value = AN().at(-1);
  for (const o of [...$("rat").options]) if (!has(o.value)) o.remove();
  ["seg", "per", "cmp", "rat", "pco"].forEach(id => $(id).onchange = render); $("ins").onchange = () => { if ($("ins").value) $("pco").value = $("ins").value; render() };
  document.querySelectorAll("#tabs button").forEach(b => b.onclick = () => { go(b.dataset.tab); render() });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", render);
  new MutationObserver(render).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  render();
}).catch(e => { $("sub").textContent = "Could not load data/explorer.json: " + e });

// Two pages from the register of companies: "Insurers and reinsurers" and "Brokers and other firms" (one type at a time).
// Both read data/register.json (or data/register_<code>.json where one explorer covers several countries), written by tools/register.py.
const { regInsurers, regFirms } = (() => {
  const el = id => document.getElementById(id), files = {}, NS = "http://www.w3.org/2000/svg", n0 = v => v.toLocaleString("en-GB");
  const esc = t => String(t).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  const css = v => getComputedStyle(document.querySelector(".viz-root")).getPropertyValue(v).trim(), hide = () => { const t = el("tip"); if (t) t.style.display = "none" };
  const mk = (n, a, p) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); p && p.appendChild(e); return e };
  const tiles = l => `<div class="tiles rgtiles">${l.filter(Boolean).map(([v, t]) => `<div class="tile"><b>${v}</b><span>${t}</span></div>`).join("")}</div>`, note = t => t ? `<p class="note">${t}</p>` : "";
  const table = (h, rows, cls) => `<div class="tw ${cls || ""}"><table><thead><tr>${h.map(x => `<th>${x}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  const good = t => `<span class="good">${t}</span>`, bad = t => `<span class="bad">${t}</span>`, options = (l, v) => l.map(([k, t]) => `<option value="${k}"${String(k) === String(v) ? " selected" : ""}>${esc(t)}</option>`).join("");

  // ---- the register: rows by year, published counts, and which years can be compared
  const MAIN = ["general", "life", "composite", "insurer"], INS = ["insurers", "micro", "hmo", "medical_aid", "reinsurers", "contact_office"];
  const BANDS = [["Life insurers", ["life"], "--series-1"], ["General insurers", ["general"], "--series-2"], ["Composite insurers", ["composite", "insurer"], "--series-3"], ["Other insurers", null, "--series-5"], ["Reinsurers", ["reinsurer", "contact_office"], "--series-4"]];
  let R, GRP, LAB, BY, CNT, FIRST, YEARS;
  function index(J) {
    R = J; GRP = {}; LAB = {}; BY = {}; CNT = {}; FIRST = {};
    J.types.forEach(([k, l, g]) => { LAB[k] = l; GRP[k] = g });
    J.rows.forEach(([y, t, n, e, x, b, s, k]) => { const r = { y, t, n, e, x, b, s, k, g: GRP[t] }, f = r.g + "|" + e; (BY[y] = BY[y] || []).push(r); if (!(FIRST[f] <= y)) FIRST[f] = y });
    J.counts.forEach(([y, t, n, s]) => { (CNT[y] = CNT[y] || {})[t] = { n, s } });
    YEARS = [...new Set([...Object.keys(BY), ...Object.keys(CNT)])].map(Number).sort((a, b) => a - b);
    for (const y in BY) BY[y].sort((a, b) => a.n.localeCompare(b.n));
  }
  const rowsOf = (y, ts) => (BY[y] || []).filter(r => ts.includes(r.t)), count = (y, t) => CNT[y]?.[t]?.n, yearsOf = ts => YEARS.filter(y => rowsOf(y, ts).length || ts.some(t => count(y, t) != null));
  const src = i => { const [l, u] = R.sources[i]; return /^https?:\/\//.test(u) ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(l)}</a>` : esc(l) }, sources = l => [...new Set(l)].map(src).join("; ");
  const basis = (y, ts) => { const l = rowsOf(y, ts).filter(r => r.b !== 3); return l.length ? (l.every(r => r.b === 1) ? "figures" : "list") : null };
  function covers(y, t) {   // a year is compared for a type when it has a (nearly) full list of that type; filled-in rows do not count
    const k = MAIN.includes(t) ? MAIN : [t], have = rowsOf(y, k).filter(r => r.b !== 3), pub = k.reduce((s, q) => s + (count(y, q) || 0), 0);
    if (have.length && pub && have.length < 0.85 * pub) return null;
    if (have.length && MAIN.includes(t)) { const ts = new Set(have.map(r => r.t)); if (!ts.has(t) && !ts.has("insurer") && !ts.has("composite") && t !== "insurer" && t !== "composite") return null }
    if (have.length) return basis(y, k);
    return GRP[t] === "insurers" && !MAIN.includes(t) && rowsOf(y, ["general"]).length && rowsOf(y, ["life"]).length && basis(y, ["general"]) === "list" ? "list" : null;
  }
  const near = (y, t, dir) => { const b = covers(y, t); return b && (dir < 0 ? YEARS.filter(v => v < y).reverse() : YEARS.filter(v => v > y)).find(v => covers(v, t) === b && (b === "list" || Math.abs(v - y) <= 2)) };
  const change = (r, on) => { if (r.b === 3) return {}; const p = near(r.y, r.t, -1), x = near(r.y, r.t, 1); return { p, x, nu: p && !on(p, r), out: x && !on(x, r) } };
  const status = (r, c) => [c.nu ? (r.b === 1 ? `No figures in ${c.p}` : good(`New since ${c.p}`)) : "", c.out ? bad(`${r.b === 1 ? "No figures" : "Not listed"} in ${c.x}`) : ""].filter(Boolean).join(", ");
  function moves(ch) {   // the two comparison tiles
    const P = [...new Set(ch.map(c => c.p).filter(Boolean))], X = [...new Set(ch.map(c => c.x).filter(Boolean))], f = ch.length && ch.filter(c => c.r.b === 1).length > ch.length / 2;
    return [P.length ? [ch.filter(c => c.nu).length, `${f ? "No figures in" : "New since"} ${P.length > 1 ? "the year before" : P[0]}`] : null, X.length ? [ch.filter(c => c.out).length, `${f ? "No figures in" : "Not listed in"} ${X.length > 1 ? "the year after" : X[0]}`] : null];
  }
  const FILL = "* Filled in, not taken from a published list. Where no list is available for a year, a company is shown if it is on both the last list before and the first list after, for gaps of up to two years, so a firm that joined or left inside the gap is missing. An insurer left off a published list is also shown if it reported figures for that year and is in the data before and after.";
  const RET = "No list of insurers is available for this year, so the page shows the insurers that reported figures; a licensed company that did not report is missing.", DATED = "Taken from the latest list and the date each licence was issued, so firms that have since left are missing.";
  const mark = (r, mixed) => r.b === 3 ? " *" : r.b === 2 ? " †" : r.b === 1 && mixed ? " ‡" : "";
  const basisNotes = (l, mixed) => [l.some(r => r.b === 1) ? (mixed ? "‡ " : "") + RET : "", l.some(r => r.b === 2) ? "† " + DATED : "", l.some(r => r.b === 3) ? FILL : ""].filter(Boolean).join(" ");

  // bars by year: solid parts are companies listed by name, the dashed part is what the published count adds
  function bars(box, vals, cur, parts, pick) {
    const W = 1150, Hh = 230, L = 44, Rm = 10, T = 18, B = 26, s = mk("svg", { viewBox: `0 0 ${W} ${Hh}`, role: "img" }, box), max = Math.max(1, ...vals.map(v => v.sum + v.more)), step = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 2500, 5000].find(q => max / q <= 5) || 10000, top = Math.ceil(max / step) * step;
    const slot = (W - L - Rm) / vals.length, bw = Math.min(60, slot * .56), yp = v => Hh - B - v / top * (Hh - T - B);
    for (let v = 0; v <= top; v += step) { mk("line", { x1: L, x2: W - Rm, y1: yp(v), y2: yp(v), stroke: css("--border") }, s); mk("text", { x: L - 6, y: yp(v) + 4, "text-anchor": "end" }, s).textContent = n0(v) }
    vals.forEach((v, i) => {
      const x = L + i * slot + (slot - bw) / 2, sel = v.y === cur, g = mk("g", { style: "cursor:pointer", "data-year": v.y }, s); let a = 0;
      mk("rect", { x: L + i * slot, y: 0, width: slot, height: Hh, fill: "transparent" }, g);
      parts.forEach(([, , c], j) => { const n = v.n[j]; if (!n) return; mk("rect", { x, y: yp(a + n), width: bw, height: Math.max(1, yp(a) - yp(a + n) - (a ? 2 : 0)), fill: css(c), "fill-opacity": sel ? 1 : .7, rx: 2 }, g); a += n });
      if (v.more) { mk("rect", { x, y: yp(a + v.more), width: bw, height: Math.max(1, yp(a) - yp(a + v.more) - 2), fill: "none", stroke: css("--text-muted"), "stroke-dasharray": "3 3", rx: 2 }, g); a += v.more }
      if (a) mk("text", { x: x + bw / 2, y: yp(a) - 5, "text-anchor": "middle" }, g).textContent = n0(a) + (v.fill ? "*" : "");
      const lb = mk("text", { x: x + bw / 2, y: Hh - 8, "text-anchor": "middle" }, g); lb.textContent = v.y; if (sel) lb.setAttribute("style", `fill:${css("--text-primary")};font-weight:700`);
      g.onmousemove = e => tip(e, `<b>${v.y}</b><br>${v.tip}${v.fill ? `<br>${v.fill} filled in *` : ""}`); g.onmouseleave = hide; g.onclick = () => { hide(); pick(v.y) };
    });
  }
  const legend = (parts, more, text) => `<div class="legend">${parts.map(p => `<span><i class="sw" style="background:${css(p[2])}"></i>${p[0]}</span>`).join("")}${more ? `<span><i class="sw" style="border:1px dashed ${css("--text-muted")}"></i>${text}</span>` : ""}</div>`;
  const MORE = "In the published count, name not available";

  // ================================================================ insurers and reinsurers
  const A = { y: null, t: "all", q: "", open: false, c: null }, F = { y: null, t: "broker", q: "", c: null };
  const insTypes = () => R.types.filter(t => INS.includes(t[2])).map(t => t[0]), LIFE = ["life", "composite", "insurer"];
  const viewTypes = v => v === "all" ? insTypes() : v === "liferi" ? insTypes().filter(t => [...LIFE, "reinsurer"].includes(t)) : [v];
  const bandOf = t => { const i = BANDS.findIndex(b => b[1] && b[1].includes(t)); return i < 0 ? 3 : i };
  // when insurers are part of the view, leave out years that say something about reinsurers or other types only
  const yearsA = ts => { const m = ts.filter(t => MAIN.includes(t)), l = m.length ? yearsOf(m) : []; return l.length ? l : yearsOf(ts) };
  const same = (a, b) => a.g === b.g && a.e === b.e || A.t === "liferi" && a.x && a.x === b.x && a.t !== "reinsurer" && b.t !== "reinsurer", onA = (y, r) => rowsOf(y, viewTypes(A.t)).some(q => same(q, r));
  // published count beyond the names: the main classes are added up together where a source does not split them the same way
  const merged = y => ["insurer", "composite"].some(t => count(y, t) != null || rowsOf(y, [t]).length);
  function extra(y, ts) { const g = {}, key = t => MAIN.includes(t) && merged(y) ? "main" : t; ts.forEach(t => { const o = g[key(t)] = g[key(t)] || { n: 0, p: 0 }; o.n += rowsOf(y, [t]).length; o.p += count(y, t) || 0 }); return Object.values(g).reduce((s, o) => s + Math.max(0, o.p - o.n), 0) }

  function drawInsurers() {
    const ts = viewTypes(A.t), yrs = yearsA(ts), y = A.y, cur = rowsOf(y, ts), what = A.t === "all" ? "Insurers and reinsurers" : A.t === "liferi" ? "Life insurers and reinsurers" : LAB[A.t], one = ts.length === 1;
    const parts = BANDS.map((b, i) => [...b, ts.filter(t => bandOf(t) === i)]).filter(b => b[3].length).map(b => b[0] === "Composite insurers" && b[3].includes("insurer") ? [b[3].includes("composite") ? "Composite, or class not stated" : LAB.insurer, ...b.slice(1)] : b), ch = cur.map(r => ({ r, ...change(r, onA) }));
    const pub = l => { const v = l.map(t => count(y, t)).filter(v => v != null); return v.length ? v.reduce((a, b) => a + b, 0) : null };
    let h = tiles([[cur.length || "–", cur.length ? `${what}, ${y}` : `No names available for ${y}`], ...(one ? [pub(ts) != null ? [n0(pub(ts)), "Published count"] : null] : parts.map(p => { const n = rowsOf(y, p[3]).length, c = pub(p[3]); return n || c ? [n0(n || c), p[0] + (n && c != null ? ` · published count ${n0(c)}` : n ? "" : " · published count, no names")] : null })), ...moves(ch)]);
    h += `<div class="grid"><div class="card wide" id="rgA"><h2>${esc(what)} by year</h2></div>`;
    const q = A.q.trim().toLowerCase(), order = R.types.map(t => t[0]), rows = ch.filter(c => !q || (c.r.n + " " + (c.r.x || "")).toLowerCase().includes(q)), hasX = cur.some(r => r.x && r.x !== r.n), hasK = cur.some(r => r.k), mixed = new Set(cur.map(r => r.b)).size > 1, hasC = ch.some(c => c.nu || c.out), nf = cur.filter(r => r.b === 3).length;
    const heads = ["Company", ...(one ? [] : ["Type"]), ...(hasX ? ["In the explorer as"] : []), ...(hasC ? ["Change"] : []), ...(hasK ? ["Authorised classes"] : [])];
    h += `<div class="card wide"><h2>${esc(what)}, ${y}${q && cur.length ? `: ${rows.length} of ${cur.length}` : nf ? `: ${cur.length}, of which ${nf} filled in *` : ""}</h2>` + (cur.length ? table(heads, rows.sort((a, b) => bandOf(a.r.t) - bandOf(b.r.t) || order.indexOf(a.r.t) - order.indexOf(b.r.t) || a.r.n.localeCompare(b.r.n)).map(c => [esc(c.r.n) + mark(c.r, mixed), ...(one ? [] : [esc(LAB[c.r.t])]), ...(hasX ? [c.r.x ? esc(c.r.x) : ""] : []), ...(hasC ? [status(c.r, c)] : []), ...(hasK ? [esc(c.r.k || "")] : [])]), "rgtxt rgscroll") : note(`Only the number is available for ${y}.`));
    const cs = ts.filter(t => count(y, t) != null).map(t => CNT[y][t].s); h += note([cur.length ? `Names: ${sources(cur.map(r => r.s))}.` : "", cs.length ? `Numbers: ${sources(cs)}.` : "", basisNotes(cur, mixed), hasK && R.classes ? esc(R.classes) : ""].filter(Boolean).join(" ")) + "</div>";
    if (R.members && A.t === "all") { const cn = [...new Set(R.members.map(m => m[0]))], my = [...new Set(R.members.map(m => m[1]))].sort(), v = my.includes(y) ? y : my.at(-1), g = (a, t) => R.members.find(m => m[0] === a && m[1] === v && m[2] === t)?.[3]; h += `<div class="card wide"><h2>Companies by country, ${v}</h2>${table(["Country", "General insurers", "Life insurers", "Reinsurers", "Total"], cn.filter(a => g(a, "general") != null || g(a, "life") != null).map(a => { const x = ["general", "life", "reinsurer"].map(t => g(a, t)); return [esc(a), ...x.map(q => q ?? "–"), x.reduce((s, q) => s + (q || 0), 0)] }))}${note("FANAF yearbooks. Pick a country above for the names.")}</div>` }

    // entries and exits: each year against the nearest earlier year with a full list of the same kind
    const mv = []; yrs.forEach(v => { const P = {}, put = (p, k, n) => { const o = P[p] = P[p] || { i: [], o: [] }; if (!o[k].includes(n)) o[k].push(n) };
      rowsOf(v, ts).forEach(r => { const c = change(r, onA); if (c.p) { P[c.p] = P[c.p] || { i: [], o: [] }; if (c.nu) put(c.p, "i", r.n) } });
      ts.forEach(t => { const p = covers(v, t) && near(v, t, -1); if (p) rowsOf(p, [t]).forEach(r => { if (r.b !== 3 && !onA(v, r)) put(p, "o", r.n) }) });
      Object.keys(P).forEach(p => mv.push([`${p} → ${v}`, esc(P[p].i.join("; ")) || "–", esc(P[p].o.join("; ")) || "–"])) });
    if (mv.length) h += `<div class="card wide"><h2>Entries and exits between years</h2>${table(["Years", "Listed for the first time or again", "No longer listed"], mv.reverse(), "rgtxt rgwrap")}${note("Each year is compared with the nearest earlier year that has a full list of the same kind. Known renames are joined; a merger, or a rename that is not known, shows as one entry and one exit.")}</div>`;

    // who was there when, closed until asked for
    const ny = YEARS.filter(v => rowsOf(v, ts).length), ent = {}; ny.forEach(v => rowsOf(v, ts).forEach(r => { const o = ent[r.g + "|" + r.e] = ent[r.g + "|" + r.e] || { y: {} }; o.y[v] = r.b === 3 ? "<b>*</b>" : r.b === 1 ? "○" : "●"; o.n = r.n; o.t = r.t; o.x = r.x || o.x }));
    const E = Object.values(ent).filter(o => !q || (o.n + " " + (o.x || "")).toLowerCase().includes(q)).sort((a, b) => bandOf(a.t) - bandOf(b.t) || order.indexOf(a.t) - order.indexOf(b.t) || a.n.localeCompare(b.n)), all = E.flatMap(o => Object.values(o.y));
    if (ny.length > 1) h += `<div class="card wide"><details id="rgGrid"${A.open ? " open" : ""}><summary>Show every company against every year (${E.length} companies)</summary>${table(["Latest name", ...ny.map(v => v === y ? `<u>${v}</u>` : v)], E.map(o => [esc(o.n), ...ny.map(v => o.y[v] || "")]), "rgdots rgscroll")}${note(`● on a published list${all.includes("○") ? "; ○ reported figures, no list for that year" : ""}${all.includes("<b>*</b>") ? "; " + FILL : "."}`)}</details></div>`;
    el("rgAbody").innerHTML = h + "</div>"; el("rgAy").value = y; const d = el("rgGrid"); if (d) d.ontoggle = () => { A.open = d.open };
    const vals = yrs.map(v => { const n = parts.map(p => rowsOf(v, p[3]).length), l = rowsOf(v, ts); return { y: v, n, sum: l.length, more: extra(v, ts), fill: l.filter(r => r.b === 3).length, tip: parts.map((p, i) => { const c = p[3].map(t => count(v, t)).filter(x => x != null); return n[i] || c.length ? `${p[0]} ${n[i] || "–"}${c.length ? ` (published count ${c.reduce((a, b) => a + b, 0)})` : ""}` : "" }).filter(Boolean).join("<br>") } }), box = el("rgA");
    box.insertAdjacentHTML("beforeend", legend(parts, vals.some(v => v.more), MORE)); bars(box, vals, y, parts, v => { A.y = v; drawInsurers() });
    box.insertAdjacentHTML("beforeend", note("Click a bar to open that year." + (vals.some(v => v.fill) ? " * includes companies filled in from the years around it." : "")));
  }

  // ================================================================ brokers and other firms
  const onF = (y, r) => rowsOf(y, [r.t]).some(q => q.e === r.e);
  function drawFirms() {
    const FT = R.types.filter(t => !INS.includes(t[2])), t = F.t, lab = LAB[t], y = F.y, yrs = yearsOf(FT.map(x => x[0])), cur = rowsOf(y, [t]), c = count(y, t), only = !YEARS.some(v => rowsOf(v, [t]).length), agents = GRP[t] === "agents" || t === "agent_company" && only, set = o => { Object.assign(F, o); el("rgFy").value = F.y; el("rgFt").value = F.t; drawFirms() };
    const ch = cur.map(r => ({ r, ...change(r, onF) })), short = cur.length && c && cur.length < .85 * c, nf = cur.filter(r => r.b === 3).length, q = F.q.trim().toLowerCase(), rows = ch.filter(x => !q || x.r.n.toLowerCase().includes(q)), hasC = ch.some(x => x.nu || x.out);
    let h = tiles([only ? null : [cur.length || "–", cur.length ? `${esc(lab)} listed by name, ${y}${nf ? ` (${nf} filled in *)` : ""}` : `No names available for ${y}`], c != null ? [n0(c), `Published count, ${y}`] : cur.length ? null : ["n/a", `No published count for ${y}`], ...moves(ch)]);
    h += `<div class="grid"><div class="card wide" id="rgF"><h2>${esc(lab)} by year</h2></div><div class="card wide"><h2>${esc(lab)}, ${y}${q && cur.length ? `: ${rows.length} of ${cur.length}` : ""}</h2>`;
    h += cur.length ? table(["Company", "First year in this data", ...(hasC ? ["Change"] : [])], rows.map(x => [esc(x.r.n) + mark(x.r, false), FIRST[x.r.g + "|" + x.r.e], ...(hasC ? [status(x.r, x)] : [])]), "rgtxt rgscroll") : note(c != null ? (agents ? "Shown as numbers only; most agents are individuals." : `Only the number is available for ${y}.`) : `Nothing has been found for ${y}.`);
    h += note([cur.length ? `Names: ${sources(cur.map(r => r.s))}.` : "", c != null ? `Count: ${src(CNT[y][t].s)}.` : "", short ? "The list is shorter than the published count, so it is not compared with other years." : "", basisNotes(cur, false)].filter(Boolean).join(" ")) + "</div>";
    h += `<div class="card wide"><h2>All types: numbers by year</h2>${table(["Type", ...yrs.map(v => v === y ? `<u>${v}</u>` : v)], FT.map(([k, l]) => [`<a href="#" data-t="${k}"${k === t ? ' style="font-weight:700"' : ""}>${esc(l)}</a>`, ...yrs.map(v => { const r = rowsOf(v, [k]), m = count(v, k); return r.length ? `<b>${n0(r.length)}</b>${r.some(x => x.b === 3) ? "*" : ""}` : m != null ? `<span class="rgmut">${n0(m)}</span>` : "" })]))}${note("Bold: companies listed by name. Grey: the published count, where no names are available. Click a type to open it.")}</div></div>`;
    el("rgFbody").innerHTML = h; el("rgFy").value = y; el("rgFbody").querySelectorAll("a[data-t]").forEach(a => a.onclick = e => { e.preventDefault(); set({ t: a.dataset.t }) });
    const vals = yrs.map(v => { const l = rowsOf(v, [t]), m = count(v, t); return { y: v, n: [l.length], sum: l.length, more: Math.max(0, (m || 0) - l.length), fill: l.filter(r => r.b === 3).length, tip: `${only ? "" : `Listed by name ${l.length || "none"}<br>`}Published count ${m != null ? n0(m) : "not available"}` } }), box = el("rgF"), parts = [["Listed by name", null, "--series-1"]];
    box.insertAdjacentHTML("beforeend", legend(only ? [] : parts, vals.some(v => v.more), only ? "Published count" : MORE)); bars(box, vals, y, parts, v => set({ y: v }));
    box.insertAdjacentHTML("beforeend", note("Click a bar to open that year." + (vals.some(v => v.fill) ? " * includes firms filled in from the lists before and after." : "")));
  }

  // ---- opening a page
  const last = ts => YEARS.filter(y => rowsOf(y, ts).some(r => r.b !== 3)).at(-1) ?? yearsOf(ts).at(-1);
  // open on the latest year that names a good part of the market, not on a year with one short list
  const fullest = ts => { const n = y => rowsOf(y, ts).filter(r => r.b !== 3).length, m = Math.max(...YEARS.map(n)); return m ? YEARS.filter(y => n(y) >= 0.6 * m).at(-1) : last(ts) };
  const bar = l => `<div class="bar rgbar">${l.join("")}</div>`, find = (id, q) => `<label>Search<input id="${id}" type="search" placeholder="Company name" value="${esc(q)}"></label>`;
  function openA(c) {
    const it = insTypes(), root = el("tab-licensed"); if (!it.length) { root.innerHTML = note("No register of insurers has been found for this market yet."); return }
    if (A.t !== "all" && A.t !== "liferi" && !it.includes(A.t)) A.t = "all"; const main = it.filter(t => MAIN.includes(t)), yrs = yearsA(it); if (A.c !== c || !yrs.includes(A.y)) A.y = fullest(main.length ? main : it); A.c = c;
    const views = [["all", "All insurers and reinsurers"], ...(it.includes("life") && it.includes("general") && it.includes("reinsurer") ? [["liferi", "Life insurers and reinsurers"]] : []), ...it.map(t => [t, LAB[t]])];
    root.innerHTML = bar([`<label>Year<select id="rgAy">${options(yrs.slice().reverse().map(v => [v, v]), A.y)}</select></label>`, `<label>Type<select id="rgAt">${options(views, A.t)}</select></label>`, find("rgAq", A.q)]) + '<div id="rgAbody"></div>';
    el("rgAy").onchange = e => { A.y = +e.target.value; drawInsurers() }; el("rgAt").onchange = e => { A.t = e.target.value; if (!yearsA(viewTypes(A.t)).includes(A.y)) A.y = last(viewTypes(A.t)); drawInsurers() }; el("rgAq").oninput = e => { A.q = e.target.value; drawInsurers() }; drawInsurers();
  }
  function openF(c) {
    const ft = R.types.filter(t => !INS.includes(t[2])), root = el("tab-firms"); if (!ft.length) { root.innerHTML = note("No list or count of brokers and other firms has been found for this market yet."); return }
    const ts = ft.map(t => t[0]), yrs = yearsOf(ts); if (!ts.includes(F.t)) F.t = ts[0]; if (F.c !== c || !yrs.includes(F.y)) F.y = last([F.t]); F.c = c;
    root.innerHTML = bar([`<label>Type of firm<select id="rgFt">${options(ft.map(([k, l]) => [k, l + (YEARS.some(v => rowsOf(v, [k]).length) ? "" : " (numbers only)")]), F.t)}</select></label>`, `<label>Year<select id="rgFy">${options(yrs.slice().reverse().map(v => [v, v]), F.y)}</select></label>`, find("rgFq", F.q)]) + '<div id="rgFbody"></div>';
    el("rgFy").onchange = e => { F.y = +e.target.value; drawFirms() }; el("rgFt").onchange = e => { F.t = e.target.value; if (!yearsOf([F.t]).includes(F.y)) F.y = last([F.t]); drawFirms() }; el("rgFq").oninput = e => { F.q = e.target.value; drawFirms() }; drawFirms();
  }
  const page = (open, id) => () => {
    const c = el("ctry"), v = c ? c.value : "", file = `data/register${c ? "_" + v : ""}.json`, go = J => { index(J); open(v) };
    if (files[file]) return go(files[file]);
    fetch(file).then(r => r.json()).then(J => { files[file] = J; if (!c || el("ctry").value === v) go(J) }).catch(e => { el(id).textContent = `Could not load ${file}: ${e}` });
  };
  return { regInsurers: page(openA, "tab-licensed"), regFirms: page(openF, "tab-firms") };
})();
if (window.KLI && KLI.addTab) { KLI.addTab("licensed", regInsurers); KLI.addTab("firms", regFirms) }

// Registered companies page: who was licensed in each year (insurers, reinsurers, brokers and other firms), who joined and who left.
// Reads data/register.json (or data/register_<code>.json where one explorer covers several countries), written by tools/register.py.
const register = (() => {
  const el = id => document.getElementById(id), files = {}, NS = "http://www.w3.org/2000/svg";
  const esc = t => String(t).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]), n0 = x => x.toLocaleString("en-GB");
  const MAIN = ["general", "life", "composite", "insurer"], BANDS = [["Life insurers", ["life"]], ["General insurers", ["general"]], ["Other insurers", ["composite", "insurer", "health", "takaful", "microinsurer", "funeral", "captive", "mutual", "public_scheme", "consortium", "hmo", "medical_aid", "other"]], ["Reinsurers", ["reinsurer", "contact_office"]], ["Brokers", ["broker", "broker_re", "reinsurance_broker", "intermediary"]], ["Other firms", null]];
  const st = { y: null, t: "all", q: "" }; let R, last = null;

  // ---- reading the register
  const isAgent = t => GRP[t] === "agents", kind = t => MAIN.includes(t) ? "main" : t;
  let GRP = {}, LAB = {}, YEARS = [], BY = {}, CNT = {}, FIRST = {};
  function index(J) {
    R = J; GRP = {}; LAB = {}; BY = {}; CNT = {}; FIRST = {};
    J.types.forEach(([k, l, g]) => { LAB[k] = l; GRP[k] = g });
    J.rows.forEach(([y, t, n, e, x, b, s]) => { const r = { y, t, n, e, x, b, s, g: GRP[t] }; (BY[y] = BY[y] || []).push(r); const k = r.g + "|" + e; if (!FIRST[k] || y < FIRST[k]) FIRST[k] = y });
    J.counts.forEach(([y, t, n, s]) => { (CNT[y] = CNT[y] || {})[t] = { n, s } });
    YEARS = [...new Set([...Object.keys(BY), ...Object.keys(CNT)])].map(Number).sort((a, b) => a - b);
    for (const y in BY) BY[y].sort((a, b) => a.n.localeCompare(b.n));
  }
  const FILL = "<b>*</b> Filled in, not taken from a published list. Where no list is available for a year, a company is shown as present if it is on both the last list before and the first list after, for gaps of up to two years. A firm that joined or left inside the gap is therefore missing. An insurer left off a published list is also shown if it reported figures for that year and is in the data before and after.";
  const rowsOf = (y, ts) => (BY[y] || []).filter(r => !ts || ts.includes(r.t));
  const basisOf = (y, t) => { const r = rowsOf(y, t && (MAIN.includes(t) ? MAIN : [t])).filter(q => q.b !== 3); return r.length ? (r.every(q => q.b === 1) ? "figures" : "list") : null };
  // a year can be compared for a type when it has a (nearly) full list of that type
  function covers(y, t) {
    const k = kind(t) === "main" ? MAIN : [t], have = rowsOf(y, k).filter(r => r.b !== 3), pr = k.reduce((s, q) => s + (CNT[y]?.[q]?.n || 0), 0);
    if (have.length && pr && have.length < 0.85 * pr) return null;
    if (have.length && MAIN.includes(t)) { const ts = new Set(have.map(r => r.t)); if (!ts.has(t) && !ts.has("insurer") && !ts.has("composite") && t !== "insurer" && t !== "composite") return null }
    if (have.length) return basisOf(y, t);
    return GRP[t] === "insurers" && !MAIN.includes(t) && rowsOf(y, ["general"]).length && rowsOf(y, ["life"]).length && basisOf(y, "general") === "list" ? "list" : null;
  }
  const near = (y, t, dir) => { const b = covers(y, t); return b && (dir < 0 ? YEARS.filter(v => v < y).reverse() : YEARS.filter(v => v > y)).find(v => covers(v, t) === b && (b === "list" || Math.abs(v - y) <= 2)) };
  const listed = (y, r) => (BY[y] || []).some(q => q.g === r.g && q.e === r.e);
  const change = r => { if (r.b === 3) return {}; const p = near(r.y, r.t, -1), x = near(r.y, r.t, 1); return { p, x, nu: p && !listed(p, r), out: x && !listed(x, r) } };

  // ---- drawing
  const css = v => getComputedStyle(document.querySelector(".viz-root")).getPropertyValue(v).trim();
  const mk = (n, a, p) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); p && p.appendChild(e); return e };
  const tile = (v, t) => `<div class="tile"><b>${v}</b><span>${t}</span></div>`, note = t => `<p class="note">${t}</p>`;
  const table = (h, rows, cls) => `<div class="tw ${cls || ""}"><table><thead><tr>${h.map(x => `<th>${x}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  const src = i => { const [l, u] = R.sources[i]; return /^https?:\/\//.test(u) ? `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(l)}</a>` : esc(l) };
  const bandOf = t => { const i = BANDS.findIndex(b => b[1] && b[1].includes(t)); return i < 0 ? 5 : i };
  const pick = () => st.t === "all" ? null : [st.t];

  const lump = y => ["insurer", "composite"].some(t => CNT[y]?.[t] || rowsOf(y, [t]).length), key = (y, t) => MAIN.includes(t) && lump(y) ? "main" : t;
  function numbers(y) {  // names by band, and how many more the regulator counted
    const ts = pick(), rows = rowsOf(y, ts).filter(r => !isAgent(r.t)), b = BANDS.map(() => 0); rows.forEach(r => b[bandOf(r.t)]++);
    const groups = {}; rows.forEach(r => { const k = key(y, r.t); (groups[k] = groups[k] || { n: 0, p: 0 }).n++ });
    Object.entries(CNT[y] || {}).forEach(([t, c]) => { if ((!ts || ts.includes(t)) && (!isAgent(t) || ts)) { const k = t === "intermediary" && groups.broker ? "broker" : key(y, t); (groups[k] = groups[k] || { n: 0, p: 0 }).p += c.n } });
    return { b, f: rows.filter(r => r.b === 3).length, named: rows.length, more: Object.values(groups).reduce((s, g) => s + Math.max(0, g.p - g.n), 0), printed: Object.values(groups).some(g => g.p) };
  }

  function chart(box) {
    const vals = YEARS.map(y => ({ y, ...numbers(y) })), used = BANDS.map((_, i) => vals.some(v => v.b[i])), any = vals.some(v => v.more), W = 1150, H = 250, L = 44, B = 26, T = 18, max = Math.max(1, ...vals.map(v => v.named + v.more)), step = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000].find(s => max / s <= 5) || 5000, top = Math.ceil(max / step) * step;
    const col = i => css(`--series-${i + 1}`), yp = v => H - B - v / top * (H - T - B), slot = (W - L - 8) / vals.length, bw = Math.min(54, slot * 0.62);
    box.insertAdjacentHTML("beforeend", `<div class="legend">${BANDS.map((b, i) => used[i] ? `<span><i class="sw" style="background:${col(i)}"></i>${b[0]}</span>` : "").join("")}${any ? `<span><i class="sw" style="border:1px dashed ${css("--text-muted")}"></i>In the published count, name not available</span>` : ""}</div>`);
    const s = mk("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Registered companies by year" }, box);
    for (let v = 0; v <= top; v += step) { mk("line", { x1: L, x2: W - 8, y1: yp(v), y2: yp(v), stroke: css("--border") }, s); mk("text", { x: L - 6, y: yp(v) + 4, "text-anchor": "end" }, s).textContent = n0(v) }
    vals.forEach((v, i) => {
      const x = L + i * slot + (slot - bw) / 2, g = mk("g", { style: "cursor:pointer", "data-year": v.y }, s); let a = 0;
      mk("rect", { x: L + i * slot, y: T - 14, width: slot, height: H - T + 12, fill: "transparent" }, g);
      v.b.forEach((n, j) => { if (!n) return; mk("rect", { x, width: bw, y: yp(a + n), height: Math.max(1, yp(a) - yp(a + n) - (yp(a) - yp(a + n) > 5 ? 2 : 0)), fill: col(j), "fill-opacity": v.y === st.y ? 1 : 0.65, rx: 2 }, g); a += n });
      if (v.more) { mk("rect", { x: x + .5, width: bw - 1, y: yp(a + v.more), height: Math.max(1, yp(a) - yp(a + v.more) - 2), fill: "none", stroke: css("--text-muted"), "stroke-dasharray": "3 3", rx: 2 }, g); a += v.more }
      if (a) mk("text", { x: x + bw / 2, y: yp(a) - 5, "text-anchor": "middle" }, g).textContent = n0(a) + (v.f ? "*" : "");
      const lb = mk("text", { x: x + bw / 2, y: H - 8, "text-anchor": "middle" }, g); lb.textContent = v.y; if (v.y === st.y) lb.setAttribute("style", `fill:${css("--text-primary")};font-weight:700`);
      g.onmousemove = e => tip(e, `<b>${v.y}</b><br>${BANDS.map((b, j) => v.b[j] ? `${b[0]} ${v.b[j]}<br>` : "").join("")}${v.f ? `of which filled in from the years around it ${v.f}<br>` : ""}${v.more ? `In the published count, not named ${n0(v.more)}<br>` : ""}${v.named ? (basisOf(v.y, null) === "figures" ? "Insurers that reported figures" : "") : "Numbers only"}`); g.onmouseleave = () => { const t = el("tip"); if (t) t.style.display = "none" };
      g.onclick = () => { st.y = v.y; draw() };
    });
  }

  function draw() {
    const root = el("tab-register"), y = st.y, ts = pick(), all = rowsOf(y, ts), q = st.q.trim().toLowerCase(), shown = all.filter(r => !q || (r.n + " " + (r.x || "")).toLowerCase().includes(q)), c = CNT[y] || {};
    const sum = l => l.reduce((s, t) => s + (c[t]?.n || 0), 0), num = l => rowsOf(y, l).length;
    const head = (l, lab) => { const n = num(l), k = new Set(Object.keys(c).filter(t => l.includes(t)).map(t => key(y, t))), p = rowsOf(y, l).every(r => k.has(key(y, r.t))) ? sum(l) : 0; return n || p ? tile(n0(n || p), lab + (n && p ? ` · published count ${n0(p)}` : n ? "" : " · published count, no names")) : "" };
    const ch = all.map(r => ({ r, ...change(r) })), prevs = [...new Set(ch.map(v => v.p).filter(Boolean))], nexts = [...new Set(ch.map(v => v.x).filter(Boolean))], N = numbers(y);
    const fg = all.length > 0 && all.filter(r => r.b === 1).length > all.length / 2, agents = Object.keys(c).filter(isAgent), focus = ts || [...MAIN, "health", "takaful", "microinsurer", "hmo", "reinsurer"], fl = ts ? LAB[st.t] : "Insurers and reinsurers";
    let h = `<div class="tiles">${N.named ? tile(n0(N.named), `${N.named === 1 ? "Company" : "Companies"} listed by name, ${y}${ts ? ": " + LAB[st.t].toLowerCase() : ""}${N.f ? ` (${N.f} filled in *)` : ""}`) : tile("–", `No names for ${y}`)}`;
    h += ts ? (c[st.t] ? tile(n0(c[st.t].n), "Published count") : "") : head([...MAIN, "health", "takaful", "microinsurer", "funeral", "captive", "mutual", "hmo", "public_scheme"], "Insurers of all kinds") + head(["reinsurer"], "Reinsurers") + head(["broker", "broker_re", "reinsurance_broker", "intermediary"], "Brokers");
    if (N.named) h += tile(prevs.length ? ch.filter(v => v.nu).length : "n/a", prevs.length ? `${fg ? "No figures in" : "New since"} ${prevs.length > 1 ? (fg ? "the year before" : "the previous list") : prevs[0]}` : "No earlier full list to compare") + tile(nexts.length ? ch.filter(v => v.out).length : "n/a", nexts.length ? `${fg ? "No figures in" : "Not listed in"} ${nexts.length > 1 ? (fg ? "the year after" : "the next list") : nexts[0]}` : "No later full list to compare");
    if (!ts && agents.length) h += tile(n0(agents.reduce((s, t) => s + c[t].n, 0)), "Agents (number only)");
    h += `</div><div class="grid"><div class="card wide" id="rgChart"><h2>${ts ? esc(LAB[st.t]) : "Registered companies"} by year</h2></div>`;

    const hasX = all.some(r => r.x), hasB = new Set(all.map(r => r.b)).size > 1, nf = all.filter(r => r.b === 3).length;
    const flag = v => (v.r.b === 1 ? [v.nu ? `No figures in ${v.p}` : "", v.out ? `<span class="bad">No figures in ${v.x}</span>` : ""] : [v.nu ? `<span class="good">New since ${v.p}</span>` : "", v.out ? `<span class="bad">Not listed in ${v.x}</span>` : ""]).filter(Boolean).join(", ");
    const order = R.types.map(t => t[0]), body = shown.map(r => ch.find(v => v.r === r)).sort((a, b) => order.indexOf(a.r.t) - order.indexOf(b.r.t) || a.r.n.localeCompare(b.r.n)).map(v => [esc(v.r.n) + (v.r.b === 3 ? " *" : v.r.b === 2 ? " †" : v.r.b === 1 && hasB ? " ‡" : ""), esc(LAB[v.r.t]), ...(hasX ? [v.r.x ? esc(v.r.x) : ""] : []), FIRST[v.r.g + "|" + v.r.e], flag(v)]);
    const used = [...new Set(all.map(r => r.s))], cs = [...new Set(Object.keys(c).filter(t => !ts || ts.includes(t)).map(t => c[t].s))];
    h += `<div class="card wide rl"><h2>${ts ? esc(LAB[st.t]) : "Companies"} listed for ${y}${all.length ? `: ${q ? `${shown.length} of ` : ""}${all.length}${nf ? `, of which ${nf} filled in *` : ""}` : ""}</h2>`;
    h += all.length ? table(["Company", "Type", ...(hasX ? ["In the explorer as"] : []), "First year in this data", "Change"], body, "rgscroll txt") : note(`No names are available for ${y}${ts ? " for this type" : ""}. Only the number is published.`);
    h += note((used.length ? `Names: ${used.map(src).join("; ")}. ` : "") + (cs.length ? `Numbers: ${cs.map(src).join("; ")}. ` : "") + (all.some(r => r.b === 1) ? `${hasB ? "‡ " : ""}No list of insurers is available for this year, so the page shows the insurers that reported figures; a licensed company that did not report is missing. ` : "") + (all.some(r => r.b === 2) ? "† Taken from the latest list and the date each licence was issued, so firms that have since left are missing. " : "") + (nf ? FILL : "")) + "</div>";

    // numbers by type and year
    const tt = R.types.filter(([k]) => !ts || k === st.t).filter(([k]) => YEARS.some(v => CNT[v]?.[k] || rowsOf(v, [k]).length));
    h += `<div class="card wide rl"><h2>Numbers by type and year</h2>${table(["Type", ...YEARS.map(v => v === y ? `<u>${v}</u>` : v)], tt.map(([k, l]) => [esc(l), ...YEARS.map(v => { const l_ = rowsOf(v, [k]), n = l_.length, z = l_.some(r => r.b === 3) ? "*" : "", p = CNT[v]?.[k]?.n; return n && p != null && p !== n ? `${n}${z} <span class="mut">(${n0(p)})</span>` : n ? n + z : p != null ? `<span class="mut">(${n0(p)})</span>` : "" })]))}${note("Companies listed by name. In brackets: the count published by the regulator or the insurers' federation, shown where it differs or where no names are published." + (R.rows.some(r => r[5] === 3) ? " An asterisk means the number includes companies filled in from the years before and after." : ""))}</div>`;
    if (R.members) { const cn = [...new Set(R.members.map(m => m[0]))], my = [...new Set(R.members.map(m => m[1]))].sort(), v = my.includes(y) ? y : my.at(-1), g = (a, t) => R.members.find(m => m[0] === a && m[1] === v && m[2] === t)?.[3]; h += `<div class="card wide rl"><h2>Companies by country, ${v}</h2>${table(["Country", "General insurers", "Life insurers", "Reinsurers", "Total"], cn.filter(a => g(a, "general") != null || g(a, "life") != null).map(a => { const x = ["general", "life", "reinsurer"].map(t => g(a, t)); return [esc(a), ...x.map(q => q ?? "–"), x.reduce((s, q) => s + (q || 0), 0)] }))}${note("FANAF yearbooks. Pick a country above for the names.")}</div>` }

    // who was there when
    const fr = R.rows.filter(r => focus.includes(r[1])), ent = {}, ys = [...new Set(fr.map(r => r[0]))].sort((a, b) => a - b);
    fr.forEach(([yy, t, n, e, x, b]) => { const k = GRP[t] + "|" + e, o = ent[k] = ent[k] || { n, y: {}, x: null, t }; o.y[yy] = b === 3 ? "<b>*</b>" : b === 1 ? "○" : "●"; o.n = n; o.t = t; o.x = o.x || x });
    const el_ = Object.values(ent).filter(o => !q || (o.n + " " + (o.x || "")).toLowerCase().includes(q)).sort((a, b) => order.indexOf(a.t) - order.indexOf(b.t) || a.n.localeCompare(b.n));
    if (ys.length > 1) h += `<div class="card wide rl"><h2>${esc(fl)}: who was listed when (${el_.length})</h2>${table(["Latest name", ...ys.map(v => v === y ? `<u>${v}</u>` : v)], el_.map(o => [esc(o.n), ...ys.map(v => o.y[v] || "")]), "rgscroll dots")}${note(`● on the list${el_.some(o => Object.values(o.y).includes("○")) ? ", ○ reported figures (no list for that year)" : ""}. A renamed company stays on one line where the rename is known.${el_.some(o => Object.values(o.y).includes("<b>*</b>")) ? " " + FILL : ""}${ts ? "" : " Pick a type above to see the same for brokers and other firms."}`)}</div>`;

    // entries and exits
    const moves = []; YEARS.forEach(v => { const l = rowsOf(v, focus), k = [...new Set(l.map(r => r.t))], P = {}; l.forEach(r => { const d = change(r); if (d.p) { const o = P[d.p] = P[d.p] || { i: [], o: [] }; if (d.nu) o.i.push(r.n) } }); k.concat(focus).forEach(t => { const p = covers(v, t) && near(v, t, -1); if (p) rowsOf(p, [t]).forEach(r => { if (!listed(v, r)) { const o = P[p] = P[p] || { i: [], o: [] }; if (!o.o.includes(r.n)) o.o.push(r.n) } }) }); Object.keys(P).forEach(p => moves.push([`${p} → ${v}`, esc(P[p].i.join("; ")) || "–", esc(P[p].o.join("; ")) || "–"])) });
    if (moves.length) h += `<div class="card wide rl wrap"><h2>${esc(fl)}: entries and exits between lists</h2>${table(["Years", "Listed for the first time or again", "No longer listed"], moves.reverse(), "txt")}${note("Compares each year with the nearest earlier year that has a full list of the same kind. A merger or an unknown rename shows as an exit and an entry.")}</div>`;
    el("rgBody").innerHTML = h + "</div>"; el("rgYear").value = y; chart(el("rgChart"));
    el("rgChart").insertAdjacentHTML("beforeend", note("Click a bar to open that year. Individual agents are left out of the chart and shown as numbers only." + (R.rows.some(r => r[5] === 3) ? " An asterisk marks a year with companies filled in from the years before and after; the note under the company list explains how." : "")));
  }

  function open(J, c) {
    index(J); if (!YEARS.length) { el("tab-register").innerHTML = '<p class="note">No register has been found for this market yet.</p>'; return }
    if (last !== c || !YEARS.includes(st.y)) st.y = YEARS.filter(y => rowsOf(y, MAIN).length).at(-1) ?? YEARS.filter(y => BY[y]).at(-1) ?? YEARS.at(-1); last = c; if (st.t !== "all" && !LAB[st.t]) st.t = "all";
    el("tab-register").innerHTML = `<div class="bar"><label>Year<select id="rgYear">${YEARS.slice().reverse().map(v => `<option>${v}</option>`).join("")}</select></label><label>Type of company<select id="rgType"><option value="all">All types</option>${J.types.map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("")}</select></label><label>Search<input id="rgFind" type="search" placeholder="Company name" value="${esc(st.q)}"></label></div><div id="rgBody"></div>`;
    el("rgType").value = st.t; el("rgYear").onchange = e => { st.y = +e.target.value; draw() }; el("rgType").onchange = e => { st.t = e.target.value; draw() }; el("rgFind").oninput = e => { st.q = e.target.value; draw() };
    draw();
  }
  return () => {
    const c = el("ctry"), v = c ? c.value : "", file = `data/register${c ? "_" + v : ""}.json`;
    if (files[file]) return open(files[file], v);
    fetch(file).then(r => r.json()).then(J => { files[file] = J; if (!c || el("ctry").value === v) open(J, v) }).catch(e => { el("tab-register").textContent = `Could not load ${file}: ${e}` });
  };
})();

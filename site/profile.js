// Country profile page: indicators, market structure, premium by class and every insurer's premium, two years side by side, in local currency and US dollars.
// Reads data/profile.json (or data/profile_<code>.json where one explorer covers several countries), written by tools/country_profile.py.
const country = (() => {
  const el = id => document.getElementById(id), esc = t => String(t).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]), files = {};
  const BASIS = { gross_premium: "gross written premium", insurance_revenue: "IFRS 17 insurance revenue" };
  const f = (x, d) => x == null ? "–" : x.toLocaleString("en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
  const loc = x => x == null ? "–" : f(x, Math.abs(x) >= 100 ? 0 : 1), usd = x => x == null ? "–" : f(x, Math.abs(x) >= 0.1 || x === 0 ? 1 : 2), pct = x => x == null ? "–" : f(100 * x, 1) + "%";
  const big = x => x >= 1e9 ? `US$ ${f(x / 1e9, 1)} bn` : `US$ ${f(x / 1e6, 1)} m`;
  let year = null;

  function table(P, y, rows, first) {  // rows: {n, a, b, share, ok, cls, mark}
    const g = P.years[y], [c1, c0] = g.cur, [r1, r0] = g.fx, p = g.prev, same = c1 === c0, d = x => x == null ? "" : x < 0 ? "bad" : "good";
    const head = p ? `<th>${p} ${esc(c0)} m</th><th>${p} US$ m</th><th>Growth, ${same ? esc(c1) : "local"}</th><th>Growth, US$</th>` : "";
    return `<div class="tw"><table><thead><tr><th>${first}</th><th>${y} ${esc(c1)} m</th><th>${y} US$ m</th>${head}<th>Share ${y}</th></tr></thead><tbody>` + rows.map(r => {
      const ua = r.a == null ? null : r.a / r1, ub = r.b == null || !r0 ? null : r.b / r0, gr = (u, v, ok) => ok && u != null && v > 0 ? u / v - 1 : null, gl = gr(r.a, r.b, r.ok && same), gu = gr(ua, ub, r.ok), sg = x => x == null ? "–" : (x > 0 ? "+" : "") + pct(x);
      return `<tr class="${r.cls || ""}"><td>${esc(r.n)}${r.mark || ""}</td><td>${loc(r.a)}</td><td>${usd(ua)}</td>` + (p ? `<td>${loc(r.b)}</td><td>${usd(ub)}</td><td class="${d(gl)}">${sg(gl)}</td><td class="${d(gu)}">${sg(gu)}</td>` : "") + `<td>${pct(r.share)}</td></tr>`;
    }).join("") + "</tbody></table></div>";
  }

  function draw(P) {
    const ys = Object.keys(P.years).sort().reverse(); if (!P.years[year]) year = ys[0];
    const y = year, g = P.years[y], p = g.prev, k = g.facts, who = P.zone ? "Country" : "Insurer", note = t => `<p class="note">${t}</p>`, tile = (v, t) => v == null ? "" : `<div class="tile"><b>${v}</b><span>${t}</span></div>`;
    const cap = P.country[0].toUpperCase() + P.country.slice(1);
    let h = `<div class="bar"><label>Year<select id="cpYear">${ys.map(q => `<option${q === y ? " selected" : ""}>${q}</option>`).join("")}</select></label><p class="note" style="margin:0 0 6px">${esc(cap)}: ${y}${p ? ` against ${p}` : ""}, in ${esc(g.cur[0])} and US dollars</p></div>`;
    h += `<div class="tiles">${tile(k.premium_usd && big(k.premium_usd), `Insurance premium, ${y}`)}${tile(k.penetration_pct && f(k.penetration_pct, 2) + "%", "Penetration (premium ÷ GDP)")}${tile(k.density_usd && "US$ " + f(k.density_usd, 2), "Density (premium per person)")}${tile(g.insurers || null, P.zone ? "Countries with figures" : `Insurers with ${y} figures`)}</div><div class="grid">`;
    const kv = rows => `<div class="tw"><table><tbody>${rows.filter(r => r[1] != null).map(r => `<tr><td>${r[0]}</td><td style="white-space:normal">${r[1]}</td></tr>`).join("")}</tbody></table></div>`;
    h += `<div class="card"><h2>${P.zone ? "Zone" : "Country"} facts, ${y}</h2>${kv([["Surface area", k.area_km2 && f(k.area_km2, 0) + " km²"], ["Population", k.population && f(k.population, 0)], ["GDP", k.gdp_usd && big(k.gdp_usd)], ["GDP per person", k.gdp_usd && k.population && "US$ " + f(k.gdp_usd / k.population, 0)], ["GDP growth", k.gdp_growth_pct != null ? f(k.gdp_growth_pct, 1) + "%" : null], ["Inflation", k.inflation_pct != null ? f(k.inflation_pct, 1) + "%" : null]])}${note("World Bank World Development Indicators, December 2026.")}</div>`;
    h += `<div class="card"><h2>Market structure, ${y}</h2>${kv([...g.segments.map(s => [`${esc(s.label)}: ${P.zone ? "countries" : "insurers"} with figures`, s.count || "not published by insurer"]), ["Supervisory authority", /^https:\/\//.test(P.regulator_url) ? `<a href="${esc(P.regulator_url)}" target="_blank" rel="noopener">${esc(P.regulator)}</a>` : esc(P.regulator)]])}${note(`Counts the ${P.zone ? "countries" : "insurers"} with a premium figure for ${y}, not the regulator's register of licensed companies.${!P.zone && g.insurers < g.segments.reduce((t, s) => t + s.count, 0) ? " An insurer writing both life and non-life is counted once in the total above." : ""}`)}</div>`;
    for (const s of g.segments) {
      const T = s.total, ok = s.basis === s.basis_prev, plain = n => !["Not split by class", "Difference from the printed total"].includes(n);
      if (s.basis) {
        const rows = s.lines.map(r => ({ n: r[0], a: r[1], b: r[2], share: r[1] != null && T[0] ? r[1] / T[0] : null, ok: ok && plain(r[0]) })).concat([{ n: "Total", a: T[0], b: T[1], share: T[0] ? 1 : null, ok, cls: "hl" }]), un = s.lines.find(r => r[0] === "Not split by class");
        h += `<div class="card wide"><h2>${esc(s.label)}: premium by class</h2>${note(cap1(BASIS[s.basis]) + "." + (ok || !s.basis_prev ? "" : ` ${p} is ${BASIS[s.basis_prev]}, so growth is not shown.`) + (s.lines.length || s.key === "medical_aid" ? "" : ` No split by class is published for ${y}.`) + (un && T[0] && un[1] > 0.05 * T[0] ? ` Part of the ${y} premium is not split by class, so class figures and their growth are too low.` : ""))}${table(P, y, rows, "Class")}</div>`;
      }
      if (s.insurers.length) {
        const n = m => s.insurers.filter(r => r[4] === m).length, main = n("gross_premium") >= n("insurance_revenue") ? "gross_premium" : "insurance_revenue", other = main === "gross_premium" ? "insurance_revenue" : "gross_premium", mixed = n(other) > 0;
        const rows = s.insurers.map(r => ({ n: r[0], mark: r[4] === main ? "" : " ‡", a: r[1], b: r[2], share: r[3], ok: r[4] === r[5], cls: r[6] ? "hl" : "" }));
        if (s.rest) rows.push({ n: "Rest of the market, no figures by insurer", a: s.rest[0], b: s.rest[1], share: s.rest[2], ok: false });
        const cur = s.insurers.filter(r => r[1] != null && r[4] === main);
        h += `<div class="card wide"><h2>${esc(s.label)}: ${P.zone ? "countries" : "insurers"} and their premium</h2>${note(cap1(BASIS[main]) + "." + (mixed ? ` ‡ ${cap1(BASIS[other])}.` : "") + (s.insurers.some(r => r[4] !== r[5]) ? " Growth is left out where the two years are on different bases." : "") + (cur.length && cur.every(r => r[3] == null) ? ` No shares: the market total is not published as ${BASIS[main]}.` : "") + (s.over ? ` The figures add up to ${f(100 * s.over, 0)}% of the published market total, so the shares are a little too high.` : ""))}${table(P, y, rows, who)}${s.gone.length ? note(`In the data for earlier years but not for ${p} or ${y}: ${s.gone.map(q => `${esc(q[0])} (last ${q[1]})`).join("; ")}.`) : ""}</div>`;
      }
    }
    if (!g.segments.some(s => s.insurers.length)) h += `<div class="card wide"><h2>Insurers</h2>${note(`No figures by insurer are published for ${y}.`)}</div>`;
    h += `<div class="card wide"><h2>Notes</h2><ul class="notes">${g.events.map(e => `<li>${esc(e)}</li>`).join("")}<li>US$ 1 = ${f(g.fx[0], 2)} ${esc(g.cur[0])} in ${y}${g.fx[1] ? ` and ${f(g.fx[1], 2)} ${esc(g.cur[1])} in ${p}` : ""} (${g.fx_source.map(esc).join("; ")}).</li>${p && g.cur[0] !== g.cur[1] ? "<li>The currency changed between the two years, so growth is shown in US dollars only.</li>" : ""}<li>Penetration and density use gross written premium where it is published, otherwise insurance revenue.</li><li>Built from ${esc(P.source)}.</li></ul></div></div>`;
    el("tab-country").innerHTML = h;
    el("cpYear").onchange = e => { year = e.target.value; draw(P) };
  }
  const cap1 = t => t[0].toUpperCase() + t.slice(1);
  return () => {
    const c = el("ctry"), file = `data/profile${c ? "_" + c.value : ""}.json`;
    if (files[file]) return draw(files[file]);
    fetch(file).then(r => r.json()).then(P => { files[file] = P; if (!c || el("ctry").value === c.value) draw(P) }).catch(e => { el("tab-country").textContent = `Could not load ${file}: ${e}` });
  };
})();

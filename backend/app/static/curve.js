// Ladekurve (charge_curve.py, v0.60.0): Diagramm je Ladevorgang
// (Ladevorgaenge-Seite) und mittlere Leistung je 5 % Akkustand (Dashboard).
// Reines Inline-SVG wie alle Diagramme dieser App, keine Bibliothek.
//
// Farben wie die Temperaturauswertung (eine Stufe dunkler als die Badges,
// siehe CLAUDE.md "Darstellung"): Leistung blau, Akkustand gruen.

(function () {
  const POWER = '#3d8ee0';
  const SOC = '#2ea87f';
  const GRID = '#2a3142';
  const MUTED = '#8b95ab';
  const lang = () => window.LADEMONITOR_LANG || 'de';
  const fmt = (n, d = 0) => Number(n).toLocaleString(lang(), {
    minimumFractionDigits: d, maximumFractionDigits: d });

  /** Runde Achsenschritte (1, 2, 5, 10, ...) fuer ein Maximum. */
  function niceMax(value) {
    if (!(value > 0)) return 1;
    const exp = Math.pow(10, Math.floor(Math.log10(value)));
    for (const m of [1, 2, 2.5, 5, 10]) {
      if (value <= m * exp) return m * exp;
    }
    return 10 * exp;
  }

  function escapeText(s) {
    return String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  }

  /** Linienzug aus Punkten mit Luecken: null trennt den Pfad. */
  function path(points, x, y) {
    let d = '';
    let pen = false;
    for (const p of points) {
      if (p.v == null) { pen = false; continue; }
      d += `${pen ? 'L' : 'M'}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`;
      pen = true;
    }
    return d;
  }

  function axisGrid(L, R, W, TOP, ih, maxKw, yKw, color) {
    let grid = '';
    for (let i = 0; i <= 4; i++) {
      const v = maxKw / 4 * i;
      const yy = yKw(v);
      grid += `<line x1="${L}" x2="${W - R}" y1="${yy}" y2="${yy}" stroke="${GRID}"/>` +
        `<text x="${L - 6}" y="${yy + 4}" fill="${color}" font-size="11" text-anchor="end">${fmt(v)}</text>`;
    }
    return grid + `<text x="${L - 6}" y="${TOP - 14}" fill="${color}" font-size="11" text-anchor="end">kW</text>`;
  }

  /** Zeitbasiert: Leistung (links, kW) und Akkustand (rechts, %) ueber die
   *  Minuten seit dem ersten Punkt. Punkte als kleine Kreise, damit eine
   *  duenne Kurve (Poller alle 5 min) nicht nach mehr aussieht, als sie ist. */
  function timeChart(pts, T) {
    const W = 640, H = 290, L = 44, R = 40, TOP = 28, B = 34;
    const iw = W - L - R, ih = H - TOP - B;
    const maxT = Math.max(...pts.map(p => p.minutes), 1);
    const maxKw = niceMax(Math.max(...pts.map(p => p.power_kw || 0), 0.1));
    const x = t => L + t / maxT * iw;
    const yKw = v => TOP + ih - v / maxKw * ih;
    const ySoc = v => TOP + ih - v / 100 * ih;

    let grid = axisGrid(L, R, W, TOP, ih, maxKw, yKw, POWER);
    for (let i = 0; i <= 4; i++) {
      grid += `<text x="${W - R + 6}" y="${ySoc(25 * i) + 4}" fill="${SOC}" font-size="11">${25 * i}</text>`;
    }
    const tStep = niceMax(maxT / 6);
    for (let t = 0; t <= maxT + 0.001; t += tStep) {
      grid += `<text x="${x(t)}" y="${H - B + 18}" fill="${MUTED}" font-size="11" text-anchor="middle">${fmt(t)}</text>`;
    }
    grid += `<text x="${W - R + 6}" y="${TOP - 14}" fill="${SOC}" font-size="11">%</text>` +
      `<text x="${L + iw / 2}" y="${H - 2}" fill="${MUTED}" font-size="11" text-anchor="middle">${escapeText(T.minutes)}</text>`;

    const kwPts = pts.map(p => ({ t: p.minutes, v: p.power_kw }));
    const socPts = pts.map(p => ({ t: p.minutes, v: p.soc }));
    const dots = (list, y, color) => list.length > 120 ? '' : list.filter(p => p.v != null)
      .map(p => `<circle cx="${x(p.t).toFixed(1)}" cy="${y(p.v).toFixed(1)}" r="2.5" fill="${color}"/>`).join('');

    return `<div class="curve-legend"><span style="color:${POWER}">━ ${escapeText(T.power)}</span>
        <span style="color:${SOC}">┅ ${escapeText(T.soc)}</span></div>
      <svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="${escapeText(T.chartLabel)}">
      ${grid}
      <path d="${path(socPts, x, ySoc)}" fill="none" stroke="${SOC}" stroke-width="2" stroke-dasharray="5 4"/>
      <path d="${path(kwPts, x, yKw)}" fill="none" stroke="${POWER}" stroke-width="2.2"/>
      ${dots(kwPts, yKw, POWER)}${dots(socPts, ySoc, SOC)}
    </svg>`;
  }

  /** Leistung je ganzem Prozent Akkustand (Mittel aller Punkte mit diesem
   *  Stand). Die Achse laeuft nur ueber den geladenen Bereich, auf 10 %
   *  gerundet - eine Ladung 20 -> 80 % soll nicht zur Haelfte leer sein. */
  function socChart(pts, T) {
    const bySoc = new Map();
    for (const p of pts) {
      if (p.power_kw == null || p.soc == null) continue;
      const k = Math.round(p.soc);
      if (!bySoc.has(k)) bySoc.set(k, []);
      bySoc.get(k).push(p.power_kw);
    }
    const rows = [...bySoc.entries()].sort((a, b) => a[0] - b[0])
      .map(([soc, list]) => ({ t: soc, v: list.reduce((a, b) => a + b, 0) / list.length }));
    if (rows.length < 2) return `<p class="tempempty">${escapeText(T.socTooFew)}</p>`;
    const W = 640, H = 290, L = 44, R = 40, TOP = 28, B = 34;
    const iw = W - L - R, ih = H - TOP - B;
    const lo = Math.max(0, Math.floor(rows[0].t / 10) * 10);
    const hi = Math.min(100, Math.max(lo + 10, Math.ceil(rows[rows.length - 1].t / 10) * 10));
    const maxKw = niceMax(Math.max(...rows.map(r => r.v), 0.1));
    const x = soc => L + (soc - lo) / (hi - lo) * iw;
    const y = v => TOP + ih - v / maxKw * ih;
    let grid = axisGrid(L, R, W, TOP, ih, maxKw, y, POWER);
    const step = hi - lo > 50 ? 20 : 10;
    for (let soc = lo; soc <= hi; soc += step) {
      grid += `<text x="${x(soc)}" y="${H - B + 18}" fill="${MUTED}" font-size="11" text-anchor="middle">${soc} %</text>`;
    }
    grid += `<text x="${L + iw / 2}" y="${H - 2}" fill="${MUTED}" font-size="11" text-anchor="middle">${escapeText(T.soc)}</text>`;
    const dots = rows.length > 120 ? '' : rows.map(r =>
      `<circle cx="${x(r.t).toFixed(1)}" cy="${y(r.v).toFixed(1)}" r="2.5" fill="${POWER}"><title>${r.t} %: ${fmt(r.v, 1)} kW</title></circle>`).join('');
    return `<div class="curve-legend"><span style="color:${POWER}">━ ${escapeText(T.power)}</span></div>
      <svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="${escapeText(T.socChartLabel)}">
      ${grid}
      <path d="${path(rows, x, y)}" fill="none" stroke="${POWER}" stroke-width="2.2"/>${dots}
    </svg>`;
  }

  const MODE_KEY = 'lademonitor.curveMode';

  /** Ein Ladevorgang, mit Umschalter Zeit / Akkustand (gemerkt im Browser). */
  window.renderChargeCurve = function (container, curve, T) {
    const pts = curve.points;
    const stats = [
      curve.max_power_kw != null ? T.peak.replace('{value}', fmt(curve.max_power_kw, 1)) : null,
      curve.avg_power_kw != null ? T.avg.replace('{value}', fmt(curve.avg_power_kw, 1)) : null,
      T.points.replace('{count}', curve.point_count).replace('{source}', T.sources[curve.source] || curve.source),
    ].filter(Boolean).join(' · ');

    const rows = pts.map(p => `<tr><td>${new Date(p.time).toLocaleTimeString(lang(), { hour: '2-digit', minute: '2-digit' })}</td>
      <td>${p.power_kw != null ? fmt(p.power_kw, 1) : '–'}</td><td>${p.soc != null ? fmt(p.soc, 0) : '–'}</td></tr>`).join('');

    container.innerHTML = `
      <div class="seg curve-mode" role="group" aria-label="${escapeText(T.modeLabel)}">
        <button type="button" data-mode="time">${escapeText(T.modeTime)}</button>
        <button type="button" data-mode="soc">${escapeText(T.modeSoc)}</button>
      </div>
      <div class="curve-chart"></div>
      <p class="chartnote">${stats}</p>
      ${curve.point_count < 8 ? `<p class="chartnote">${escapeText(T.sparse)}</p>` : ''}
      <details class="help"><summary>${escapeText(T.asTable)}</summary>
        <div class="tablewrap"><table><thead><tr><th>${escapeText(T.colTime)}</th><th>kW</th><th>%</th></tr></thead>
        <tbody>${rows}</tbody></table></div></details>`;

    const chart = container.querySelector('.curve-chart');
    const buttons = container.querySelectorAll('.curve-mode button');
    function show(mode) {
      buttons.forEach(b => {
        const on = b.dataset.mode === mode;
        b.classList.toggle('active', on);
        b.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      chart.innerHTML = mode === 'soc' ? socChart(pts, T) : timeChart(pts, T);
      try { localStorage.setItem(MODE_KEY, mode); } catch (e) { /* privat */ }
    }
    buttons.forEach(b => b.addEventListener('click', () => show(b.dataset.mode)));
    let initial = 'time';
    try { initial = localStorage.getItem(MODE_KEY) === 'soc' ? 'soc' : 'time'; } catch (e) { /* privat */ }
    show(initial);
  };

  /** Kurve nach Akkustand ueber viele Ladungen: Punktwolke (je Ladung und
   *  ganzem Prozent ein Punkt) plus Trendlinie durch die Mittel je 5 %-Stufe.
   *  Die Wolke zeigt die Streuung - ohne sie wirkte die Linie sicherer, als
   *  die Daten hergeben (wie beim Temperaturdiagramm). */
  window.renderSocProfile = function (container, series, T, color) {
    const W = 900, H = 260, L = 44, R = 30, TOP = 28, B = 34;
    const iw = W - L - R, ih = H - TOP - B;
    const cloud = series.points || [];
    const maxKw = niceMax(Math.max(...cloud.map(p => p[1]), ...series.steps.map(s => s.avg_power_kw), 0.1));
    const x = soc => L + soc / 100 * iw;
    const y = v => TOP + ih - v / maxKw * ih;
    let grid = axisGrid(L, R, W, TOP, ih, maxKw, y, MUTED);
    for (let soc = 0; soc <= 100; soc += 20) {
      grid += `<text x="${x(soc)}" y="${H - B + 18}" fill="${MUTED}" font-size="11" text-anchor="middle">${soc} %</text>`;
    }
    const opacity = cloud.length > 1500 ? 0.18 : cloud.length > 400 ? 0.28 : 0.4;
    const dots = cloud.map(p =>
      `<circle cx="${x(p[0]).toFixed(1)}" cy="${y(p[1]).toFixed(1)}" r="2.4" fill="${color}" fill-opacity="${opacity}"/>`).join('');
    const trend = series.steps.map(s => ({ t: s.soc_from + (s.soc_to - s.soc_from) / 2, v: s.avg_power_kw, s }));
    const trendPath = path(trend, x, y);
    const marks = trend.map(p => {
      const title = T.barTitle.replace('{from}', p.s.soc_from).replace('{to}', p.s.soc_to)
        .replace('{value}', fmt(p.v, 1)).replace('{count}', p.s.sessions);
      return `<circle cx="${x(p.t).toFixed(1)}" cy="${y(p.v).toFixed(1)}" r="3.5" fill="${color}"
        stroke="#171e2e" stroke-width="1.5"><title>${escapeText(title)}</title></circle>`;
    }).join('');
    const rows = series.steps.map(s => `<tr><td>${s.soc_from}–${s.soc_to} %</td>
      <td>${fmt(s.avg_power_kw, 1)}</td><td>${s.sessions}</td></tr>`).join('');
    container.innerHTML = `<div class="curve-legend"><span style="color:${color}">● ${escapeText(T.legendCloud)}</span>
        <span style="color:${color}">━ ${escapeText(T.legendTrend)}</span></div>
      <svg viewBox="0 0 ${W} ${H}" width="100%" role="img"
        aria-label="${escapeText(T.profileLabel)}">${grid}${dots}
        ${trend.length > 1 ? `<path d="${trendPath}" fill="none" stroke="#171e2e" stroke-width="5" stroke-linejoin="round"/>
        <path d="${trendPath}" fill="none" stroke="${color}" stroke-width="2.5" stroke-linejoin="round"/>` : ''}${marks}</svg>
      ${rows ? `<details class="help"><summary>${escapeText(T.asTable)}</summary>
        <div class="tablewrap"><table><thead><tr><th>${escapeText(T.colSoc)}</th><th>kW</th>
        <th>${escapeText(T.colSessions)}</th></tr></thead><tbody>${rows}</tbody></table></div></details>` : ''}`;
  };

  window.CURVE_COLORS = { AC: '#3d8ee0', DC: '#bd8a26' };
})();

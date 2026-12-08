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

  /** Ein Ladevorgang: Leistung (links, kW) und Akkustand (rechts, %) ueber
   *  die Minuten seit dem ersten Punkt. Punkte als kleine Kreise, damit eine
   *  duenne Kurve (Poller alle 5 min) nicht nach mehr aussieht, als sie ist. */
  window.renderChargeCurve = function (container, curve, T) {
    const pts = curve.points;
    const W = 640, H = 290, L = 44, R = 40, TOP = 28, B = 34;
    const iw = W - L - R, ih = H - TOP - B;
    const maxT = Math.max(...pts.map(p => p.minutes), 1);
    const maxKw = niceMax(Math.max(...pts.map(p => p.power_kw || 0), 0.1));
    const x = t => L + t / maxT * iw;
    const yKw = v => TOP + ih - v / maxKw * ih;
    const ySoc = v => TOP + ih - v / 100 * ih;

    let grid = '';
    for (let i = 0; i <= 4; i++) {
      const v = maxKw / 4 * i;
      const yy = yKw(v);
      grid += `<line x1="${L}" x2="${W - R}" y1="${yy}" y2="${yy}" stroke="${GRID}"/>` +
        `<text x="${L - 6}" y="${yy + 4}" fill="${POWER}" font-size="11" text-anchor="end">${fmt(v)}</text>` +
        `<text x="${W - R + 6}" y="${yy + 4}" fill="${SOC}" font-size="11">${25 * i}</text>`;
    }
    const tStep = niceMax(maxT / 6);
    for (let t = 0; t <= maxT + 0.001; t += tStep) {
      grid += `<text x="${x(t)}" y="${H - B + 18}" fill="${MUTED}" font-size="11" text-anchor="middle">${fmt(t)}</text>`;
    }
    grid += `<text x="${L - 6}" y="${TOP - 14}" fill="${POWER}" font-size="11" text-anchor="end">kW</text>` +
      `<text x="${W - R + 6}" y="${TOP - 14}" fill="${SOC}" font-size="11">%</text>` +
      `<text x="${L + iw / 2}" y="${H - 2}" fill="${MUTED}" font-size="11" text-anchor="middle">${escapeText(T.minutes)}</text>`;

    const kwPts = pts.map(p => ({ t: p.minutes, v: p.power_kw }));
    const socPts = pts.map(p => ({ t: p.minutes, v: p.soc }));
    const dots = (list, y, color) => list.length > 120 ? '' : list.filter(p => p.v != null)
      .map(p => `<circle cx="${x(p.t).toFixed(1)}" cy="${y(p.v).toFixed(1)}" r="2.5" fill="${color}"/>`).join('');

    const svg = `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="${escapeText(T.chartLabel)}">
      ${grid}
      <path d="${path(socPts, x, ySoc)}" fill="none" stroke="${SOC}" stroke-width="2" stroke-dasharray="5 4"/>
      <path d="${path(kwPts, x, yKw)}" fill="none" stroke="${POWER}" stroke-width="2.2"/>
      ${dots(kwPts, yKw, POWER)}${dots(socPts, ySoc, SOC)}
    </svg>`;

    const stats = [
      curve.max_power_kw != null ? T.peak.replace('{value}', fmt(curve.max_power_kw, 1)) : null,
      curve.avg_power_kw != null ? T.avg.replace('{value}', fmt(curve.avg_power_kw, 1)) : null,
      T.points.replace('{count}', curve.point_count).replace('{source}', T.sources[curve.source] || curve.source),
    ].filter(Boolean).join(' · ');

    const rows = pts.map(p => `<tr><td>${new Date(p.time).toLocaleTimeString(lang(), { hour: '2-digit', minute: '2-digit' })}</td>
      <td>${p.power_kw != null ? fmt(p.power_kw, 1) : '–'}</td><td>${p.soc != null ? fmt(p.soc, 0) : '–'}</td></tr>`).join('');

    container.innerHTML = `
      <div class="curve-legend"><span style="color:${POWER}">━ ${escapeText(T.power)}</span>
        <span style="color:${SOC}">┅ ${escapeText(T.soc)}</span></div>
      ${svg}
      <p class="chartnote">${stats}</p>
      ${curve.point_count < 8 ? `<p class="chartnote">${escapeText(T.sparse)}</p>` : ''}
      <details class="help"><summary>${escapeText(T.asTable)}</summary>
        <div class="tablewrap"><table><thead><tr><th>${escapeText(T.colTime)}</th><th>kW</th><th>%</th></tr></thead>
        <tbody>${rows}</tbody></table></div></details>`;
  };

  /** Mittlere Leistung je Stufe Akkustand, eine Saeule je Stufe ueber der
   *  ganzen Achse 0-100 % (fehlende Stufen bleiben leer, statt die Achse
   *  zusammenzuschieben). */
  window.renderSocProfile = function (container, series, T, color) {
    const W = 900, H = 240, L = 44, R = 30, TOP = 28, B = 34;
    const iw = W - L - R, ih = H - TOP - B;
    const step = 5;
    const maxKw = niceMax(Math.max(...series.steps.map(s => s.avg_power_kw), 0.1));
    const x = soc => L + soc / 100 * iw;
    const y = v => TOP + ih - v / maxKw * ih;
    let grid = '';
    for (let i = 0; i <= 4; i++) {
      const v = maxKw / 4 * i;
      grid += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="${GRID}"/>` +
        `<text x="${L - 6}" y="${y(v) + 4}" fill="${MUTED}" font-size="11" text-anchor="end">${fmt(v)}</text>`;
    }
    for (let soc = 0; soc <= 100; soc += 20) {
      grid += `<text x="${x(soc)}" y="${H - B + 18}" fill="${MUTED}" font-size="11" text-anchor="middle">${soc} %</text>`;
    }
    grid += `<text x="${L - 6}" y="${TOP - 14}" fill="${MUTED}" font-size="11" text-anchor="end">kW</text>`;
    const bw = iw / (100 / step) - 3;
    const bars = series.steps.map(s => {
      const top = y(s.avg_power_kw);
      const title = T.barTitle.replace('{from}', s.soc_from).replace('{to}', s.soc_to)
        .replace('{value}', fmt(s.avg_power_kw, 1)).replace('{count}', s.sessions);
      return `<rect x="${(x(s.soc_from) + 1.5).toFixed(1)}" y="${top.toFixed(1)}" width="${bw.toFixed(1)}"
        height="${(TOP + ih - top).toFixed(1)}" rx="2" fill="${color}"><title>${escapeText(title)}</title></rect>`;
    }).join('');
    const rows = series.steps.map(s => `<tr><td>${s.soc_from}–${s.soc_to} %</td>
      <td>${fmt(s.avg_power_kw, 1)}</td><td>${s.sessions}</td></tr>`).join('');
    container.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img"
        aria-label="${escapeText(T.profileLabel)}">${grid}${bars}</svg>
      <details class="help"><summary>${escapeText(T.asTable)}</summary>
        <div class="tablewrap"><table><thead><tr><th>${escapeText(T.colSoc)}</th><th>kW</th>
        <th>${escapeText(T.colSessions)}</th></tr></thead><tbody>${rows}</tbody></table></div></details>`;
  };

  window.CURVE_COLORS = { AC: '#3d8ee0', DC: '#bd8a26' };
})();

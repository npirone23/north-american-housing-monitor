/* North American Housing Monitor - client. All numbers come from data/dashboard.json, built by the
   Python pipeline from official sources. Nothing here invents observations. */
{
const $ = (s, el = document) => el.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const C = {accent:'#5aa2ff', ca:'#ef5350', us:'#5aa2ff', green:'#2fbf71', red:'#ef5350', amber:'#f2a93b', muted:'#9aa8bc', grid:'#1d2a42', ink:'#e8edf4', violet:'#a98bff'};
const PALETTE = ['#5aa2ff','#ef5350','#2fbf71','#f2a93b','#a98bff','#4dd0e1','#f06292','#c5e1a5'];
let D = null;

const NAV = [
  ['Research terminal', [
    ['brief','Daily Market Brief'],
    ['overview','Executive Overview'],
    ['canada','Canadian Housing Market'],
    ['us','U.S. Housing Market'],
    ['compare','Canada vs. U.S. Cycle Overlay'],
    ['risk','Housing Bubble Risk Index'],
  ]],
  ['Canadian housing detail', [
    ['supply','Housing Supply'],
    ['rental','Rental Market'],
    ['regional','Regional Markets'],
    ['policy','Government Intervention Tracker'],
  ]],
  ['Tools', [
    ['explorer','Chart Explorer'],
    ['stress','Mortgage Stress Test'],
    ['invest','Rental Property Calculator'],
  ]],
  ['Operations', [
    ['sources','Data Sources & Methodology'],
    ['health','System Health'],
    ['checklist','Development Checklist'],
  ]],
];

// ---------------- formatting ----------------
const fmt = (v, d = 2) => v == null || isNaN(v) ? 'n/a' : (Math.abs(v) >= 10000 ? v.toLocaleString('en-CA', {maximumFractionDigits: 0}) : v.toLocaleString('en-CA', {minimumFractionDigits: d, maximumFractionDigits: d}));
const sgn = (v, d = 2, u = '') => v == null || isNaN(v) ? 'n/a' : (v > 0 ? '+' : '') + fmt(v, d) + u;
const ym = s => s ? s.slice(0, 7) : 'n/a';
const S = k => D.series[k];
const riskColor = v => v == null ? C.muted : v <= 20 ? '#2fbf71' : v <= 40 ? '#8bc34a' : v <= 60 ? '#f2a93b' : v <= 80 ? '#f57c00' : '#ef5350';
const pctColor = (v, dir) => { if (v == null || !dir) return C.muted; const r = dir === 'risk' ? v : 100 - v; return r >= 80 ? C.red : r >= 60 ? C.amber : r <= 30 ? C.green : '#c9d16a'; };

// ---------------- data transforms (for charts & explorer) ----------------
function pts(k) { const s = S(k); return s ? s.dates.map((d, i) => [d, s.values[i]]) : []; }
function periodsPerYear(k) { const f = S(k).meta.chart_freq || S(k).meta.freq; return f === 'A' ? 1 : f === 'Q' ? 4 : 12; }
function transform(k, mode, base) {
  const p = pts(k); const n = periodsPerYear(k); const x = p.map(a => a[0]); const v = p.map(a => a[1]);
  // look up the value j periods earlier by calendar month, not row position, so gaps in the data give no value
  const month = d => +d.slice(0, 4) * 12 + +d.slice(5, 7); const byMonth = new Map(p.map(a => [month(a[0]), a[1]]));
  const prior = (i, j) => byMonth.get(month(x[i]) - j * 12 / n);
  const lag = (j) => v.map((a, i) => prior(i, j) ? (a / prior(i, j) - 1) * 100 : null);
  const ma = (w) => v.map((a, i) => i >= w - 1 ? v.slice(i - w + 1, i + 1).reduce((s, b) => s + b, 0) / w : null);
  let y;
  switch (mode) {
    case 'yoy': y = lag(n); break;
    case 'pop': y = lag(1); break;
    case 'r3': y = lag(n === 4 ? 1 : 3); break;
    case 'r6': y = lag(n === 4 ? 2 : 6); break;
    case 'diff12': y = v.map((a, i) => prior(i, n) != null ? a - prior(i, n) : null); break;
    case 'ma3': y = ma(n === 4 ? 1 : 3); break;
    case 'ma6': y = ma(n === 4 ? 2 : 6); break;
    case 'ma12': y = ma(n); break;
    case 'z': { const w = n * 10; y = v.map((a, i) => { if (i < w - 1) return null; const s = v.slice(i - w + 1, i + 1); const m = s.reduce((q, b) => q + b, 0) / w; const sd = Math.sqrt(s.reduce((q, b) => q + (b - m) ** 2, 0) / w); return sd ? (a - m) / sd : null; }); break; }
    case 'pct': y = v.map((a, i) => { const s = v.slice(0, i + 1); if (s.length < 20) return null; return (s.filter(b => b < a).length + 0.5 * s.filter(b => b === a).length) / s.length * 100; }); break;
    case 'dd': { let pk = -Infinity; y = v.map(a => { pk = Math.max(pk, a); return (a / pk - 1) * 100; }); break; }
    case 'index': { const i0 = x.findIndex(d => d >= base); const b = i0 >= 0 ? v[i0] : null; y = v.map(a => b ? a / b * 100 : null); break; }
    default: y = v;
  }
  return {x, y};
}
const MODES = [['level','Level'],['yoy','Y/Y %'],['pop','Period %'],['r3','3-month %'],['r6','6-month %'],['diff12','12-month change'],['ma3','3m MA'],['ma6','6m MA'],['ma12','12m MA'],['z','Rolling 10y z-score'],['pct','Expanding percentile'],['dd','Drawdown from peak %'],['index','Index = 100 at date']];

// ---------------- charts ----------------
function baseLayout(extra = {}) {
  return Object.assign({
    paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)', font: {family: 'Inter, sans-serif', color: C.ink, size: 12},
    margin: {l: 52, r: 16, t: 10, b: 36}, hovermode: 'x unified', showlegend: true,
    legend: {orientation: 'h', y: -0.16, font: {size: 11.5}},
    xaxis: {gridcolor: C.grid, linecolor: C.grid, zeroline: false},
    yaxis: {gridcolor: C.grid, linecolor: C.grid, zerolinecolor: '#33456a'},
  }, extra);
}
const CFG = {displaylogo: false, responsive: true, modeBarButtonsToRemove: ['lasso2d', 'select2d', 'autoScale2d'], toImageButtonOptions: {format: 'png', scale: 2}};
function recessionShapes(start) {
  const r = S('us_rec'); if (!r) return [];
  const out = []; let s0 = null;
  r.dates.forEach((d, i) => { if (r.values[i] === 1 && s0 == null) s0 = d; if (r.values[i] === 0 && s0 != null) { out.push([s0, d]); s0 = null; } });
  if (s0) out.push([s0, r.dates[r.dates.length - 1]]);
  return out.filter(a => !start || a[1] >= start).map(([a, b]) => ({type: 'rect', xref: 'x', yref: 'paper', x0: a, x1: b, y0: 0, y1: 1, fillcolor: 'rgba(154,168,188,.10)', line: {width: 0}, layer: 'below'}));
}
function eventShapes(which, start) {
  const pol = which === 'policy';
  return (D.events || []).filter(e => (pol ? e.kind === 'policy' && e.label.endsWith('in effect') : !e.kind && e.country === which) && (!start || e.date >= start))
    .map(e => ({type: 'line', xref: 'x', yref: 'paper', x0: e.date, x1: e.date, y0: 0, y1: 1, line: {color: pol ? 'rgba(169,139,255,.55)' : 'rgba(242,169,59,.35)', width: 1, dash: 'dot'}}));
}
function lineChart(el, keys, opts = {}) {
  const traces = keys.filter(k => S(k)).map((k, i) => {
    const t = transform(k, opts.mode || 'level', opts.base);
    let x = t.x, y = t.y;
    if (opts.start) { const j = x.findIndex(d => d >= opts.start); if (j > 0) { x = x.slice(j); y = y.slice(j); } }
    return {x, y, name: opts.names?.[i] || S(k).meta.name, type: 'scatter', mode: 'lines', line: {width: 1.8, color: opts.colors?.[i] || PALETTE[i % PALETTE.length]}, connectgaps: false, yaxis: opts.y2?.includes(k) ? 'y2' : 'y'};
  });
  const shapes = [];
  if (opts.recessions) shapes.push(...recessionShapes(opts.start));
  if (opts.events) shapes.push(...eventShapes(opts.events, opts.start));
  if (opts.policy) shapes.push(...eventShapes('policy', opts.start));
  if (opts.hline != null) shapes.push({type: 'line', xref: 'paper', x0: 0, x1: 1, y0: opts.hline, y1: opts.hline, line: {color: '#55657f', width: 1, dash: 'dash'}});
  const lay = baseLayout({shapes, yaxis: {gridcolor: C.grid, title: {text: opts.ytitle || '', font: {size: 11}}}});
  if (opts.y2) lay.yaxis2 = {overlaying: 'y', side: 'right', showgrid: false, title: {text: opts.y2title || '', font: {size: 11}}};
  if (traces.length === 1 && !opts.legend) lay.showlegend = false;
  Plotly.newPlot(el, traces, lay, CFG);
}
function chartCard(id, title, keys, opts = {}) {
  const srcs = [...new Set(keys.filter(k => S(k)).map(k => { const m = S(k).meta; return m.derived ? 'Derived' : `${m.source.replace(' (Federal Reserve Bank of St. Louis)', '')} ${m.sid}`; }))].join(' · ');
  const last = keys.filter(k => S(k)).map(k => ym(S(k).stats?.latest_date)).sort().pop();
  return `<div class="chartcard"><h3>${esc(title)}</h3><div class="src">${esc(srcs)} · latest ${esc(last)}</div><div class="chart ${opts.tall ? 'tall' : ''}" id="${id}"></div></div>`;
}

// ---------------- components ----------------
function spark(k, n = 60) {
  const s = S(k); if (!s) return '';
  const v = s.values.slice(-n); const mn = Math.min(...v), mx = Math.max(...v); const W = 200, H = 34;
  const p = v.map((a, i) => `${(i / (v.length - 1) * W).toFixed(1)},${(H - 3 - (mx === mn ? .5 : (a - mn) / (mx - mn)) * (H - 6)).toFixed(1)}`).join(' ');
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none"><polyline points="${p}" fill="none" stroke="${C.accent}" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg>`;
}
function kpi(k, label, opts = {}) {
  const s = S(k); if (!s || !s.stats) return '';
  const st = s.stats, m = s.meta; const d = opts.dec ?? 2; const u = opts.unit ?? '';
  const tr = st.trend === 'up' ? '▲' : st.trend === 'down' ? '▼' : '■';
  const trc = m.higher ? ((st.trend === 'up') === (m.higher === 'risk') && st.trend !== 'flat' ? 'down' : st.trend === 'flat' ? 'flat' : 'up') : 'flat';
  const src = m.derived ? 'Derived' : m.source.replace('Statistics Canada Web Data Service', 'StatCan').replace('Bank of Canada Valet API', 'BoC Valet').replace(' (Federal Reserve Bank of St. Louis)', '');
  return `<div class="card">
    <div class="t">${esc(label || m.name)}</div>
    <div class="v">${fmt(st.latest, d)}${u}<small>${esc(opts.units ?? '')}</small></div>
    <div class="chg"><span class="${trc}">${tr} ${esc(st.trend)}</span><span>prev ${fmt(st.previous, d)}</span>${opts.noPct ? `<span>Δ ${sgn(st.chg_prev, d)}</span>` : `<span>${sgn(st.pct_prev, 1, '%')}</span>`}<span>y/y ${opts.noPct ? sgn(st.yoy_chg, d) : sgn(st.yoy_pct, 1, '%')}</span></div>
    ${spark(k)}
    <dl><dt>Hist. avg (since ${esc(st.hist_start.slice(0, 4))})</dt><dd>${fmt(st.hist_avg, d)}</dd><dt>Percentile</dt><dd>${fmt(st.percentile, 0)}</dd></dl>
    <div class="foot"><span>${esc(ym(st.latest_date))} · ${esc(src)}</span><span class="pill r-${esc(st.risk)}">${esc(st.risk === 'neutral' ? 'context' : st.risk)}</span></div>
  </div>`;
}
function gauge(r, title) {
  const v = r.composite;
  return `<div class="panel gauge"><h3>${esc(title)}</h3>
    <div class="big" style="color:${riskColor(v)}">${v == null ? '—' : fmt(v, 0)}<span style="font-size:20px;color:var(--muted)"> / 100</span></div>
    <div class="cls" style="color:${riskColor(v)}">${esc(r.classification)}</div>
    <div class="meter">${v == null ? '' : `<i style="left:calc(${v}% - 1px)"></i>`}</div>
    <div class="scale"><span>Low</span><span>Moderate</span><span>Elevated</span><span>High</span><span>Extreme</span></div>
    <div class="note">As of ${esc(r.as_of)} · coverage ${Math.round(r.coverage * 100)}% · confidence ${esc(r.confidence)}${r.prev_month != null && v != null ? ` · 1m ${sgn(v - r.prev_month, 1)}` : ''}${r.prev_year != null && v != null ? ` · 12m ${sgn(v - r.prev_year, 1)}` : ''}</div>
  </div>`;
}
function catBars(r, weights) {
  return `<div class="bars">${r.categories.map(c => `<div class="row"><span>${esc(c.label)} <span class="note">${weights ? weights[c.key] : c.weight}%</span></span>
    <div class="track">${c.score == null ? '' : `<div class="fill" style="width:${c.score}%;background:${riskColor(c.score)}"></div>`}</div>
    <span class="v">${c.score == null ? '<span class="na">n/a</span>' : fmt(c.score, 0)}</span></div>`).join('')}</div>`;
}
function subBars(r) {
  return `<div class="bars">${r.subindices.map(c => `<div class="row"><span>${esc(c.label)}</span>
    <div class="track">${c.score == null ? '' : `<div class="fill" style="width:${c.score}%;background:${riskColor(c.score)}"></div>`}</div>
    <span class="v">${c.score == null ? '<span class="na">n/a</span>' : fmt(c.score, 0)}</span></div>`).join('')}</div>`;
}

// ---------------- pages ----------------
const PAGES = {};

PAGES.overview = () => {
  const ca = D.risk.CA, us = D.risk.US, sm = D.summary;
  const KP = [
    ['ca_policy', 'Bank of Canada policy rate', {unit: '%', noPct: true}],
    ['ca_mort5', '5-year conventional mortgage rate (posted)', {unit: '%', noPct: true}],
    ['ca_unrate', 'Unemployment rate, Canada', {unit: '%', noPct: true, dec: 1}],
    ['ca_starts', 'Housing starts (SAAR)', {units: 'k', dec: 1}],
    ['ca_nhpi', 'New Housing Price Index', {dec: 1}],
    ['ca_bis_real', 'Real residential property prices (BIS, 2010=100)', {dec: 1}],
    ['ca_real_dd', 'Real house prices, % from peak', {unit: '%', noPct: true, dec: 1}],
    ['ca_ptoi', 'Price-to-income index (avg = 100)', {dec: 1}],
    ['ca_debt_di', 'Household debt to disposable income', {unit: '%', noPct: true, dec: 1}],
    ['ca_mdsr', 'Mortgage debt service ratio', {unit: '%', noPct: true}],
    ['ca_mort_arrears', 'Mortgages in arrears (TransUnion / BoC)', {unit: '%', noPct: true}],
    ['ca_rmcred_yoy', 'Residential mortgage credit growth', {unit: '%', noPct: true, dec: 1}],
    ['ca_pop_yoy', 'Population growth, y/y', {unit: '%', noPct: true}],
    ['ca_resinv_yoy', 'Real residential investment growth, y/y', {unit: '%', noPct: true, dec: 1}],
    ['ca_gdp_yoy', 'Real GDP growth, y/y', {unit: '%', noPct: true}],
    ['ca_cpi_yoy', 'CPI inflation, y/y', {unit: '%', noPct: true, dec: 1}],
    ['ca_gov5', 'GoC 5-year bond yield', {unit: '%', noPct: true}],
    ['r_ca_mos_new', 'Months of unsold new inventory (CMAs)', {noPct: true, dec: 1}],
    ['r_ca_vacancy', 'Rental vacancy rate (CMAs, Oct.)', {unit: '%', noPct: true, dec: 1}],
  ];
  const missing = ['National MLS benchmark and average home prices, home sales, sales-to-new-listings ratio and months of resale inventory (CREA: republication needs CREA\'s written consent)', 'CBA 90+ day mortgage arrears (TransUnion-based arrears shown instead)', 'New-home and pre-construction sales (BILD / Altus / Urbanation, licensed)'];
  return `
  <div class="pagehead"><div><h1>Executive Overview</h1><p>${esc(sm.headline)}</p></div></div>
  <a class="briefbar" id="ovBrief" href="#brief" hidden></a>
  <div class="hero">
    ${gauge(ca, 'Canadian Housing Bubble Risk Index')}
    <div class="panel"><h3>What drives the Canadian score</h3><div class="sub">Category scores are historical percentiles in the risk direction (0 = least risky reading on record, 100 = most).</div>${catBars(ca)}</div>
  </div>
  <div class="grid g2 section" style="margin-top:14px">
    <div class="panel"><h3>Canadian sub-indices</h3><div class="sub">Structural vulnerability is not the same as an imminent breakdown.</div>${subBars(ca)}</div>
    <div class="panel"><h3>Comparative snapshot</h3>
      <div class="bars">
        <div class="row"><span>Canada risk index</span><div class="track">${ca.composite == null ? '' : `<div class="fill" style="width:${ca.composite}%;background:${riskColor(ca.composite)}"></div>`}</div><span class="v">${ca.composite == null ? 'n/a' : fmt(ca.composite, 0)}</span></div>
        <div class="row"><span>U.S. risk index</span><div class="track">${us.composite == null ? '' : `<div class="fill" style="width:${us.composite}%;background:${riskColor(us.composite)}"></div>`}</div><span class="v">${us.composite == null ? 'n/a' : fmt(us.composite, 0)}</span></div>
        ${['mortgage', 'household'].map(k => { const a = ca.subindices.find(x => x.key === k), b = us.subindices.find(x => x.key === k); return `<div class="row"><span>${esc(a.label)}: CA / US</span><div class="track"><div class="fill" style="width:${a.score ?? 0}%;background:${C.ca}"></div></div><span class="v">${fmt(a.score, 0)} / ${fmt(b.score, 0)}</span></div>`; }).join('')}
      </div>
      <p class="note">U.S. national real house price peak: ${esc(ym(D.peaks.US))}. Canada: ${esc(ym(D.peaks.CA))} (BIS real prices, detected from data). Similarity Index and cycle-stage monitor arrive in Phase 3. <a href="#compare">Open the cycle overlay →</a></p>
    </div>
  </div>
  <div class="section"><h2>Headline indicators, Canada</h2>
    <div class="grid kpis">${KP.map(a => kpi(...a)).join('')}</div>
    <p class="note" style="margin-top:8px">Not yet available (no free official feed integrated; see the checklist): ${missing.map(esc).join(' · ')}.</p>
  </div>
  <div class="grid g2 section">
    <div class="panel"><h3>What changed in the latest releases</h3><ul class="list">${sm.facts.map(f => `<li>${esc(f)}</li>`).join('')}</ul></div>
    <div class="panel"><h3>Evidence on the thesis</h3>
      <div class="ev"><h3><span class="dot" style="background:${C.red}"></span>Consistent with housing-led deterioration</h3><ul class="list">${sm.supports_thesis.map(f => `<li>${esc(f)}</li>`).join('') || '<li class="na">None flagged</li>'}</ul></div>
      <div class="ev" style="margin-top:10px"><h3><span class="dot" style="background:${C.green}"></span>Contradicts or weakens it</h3><ul class="list">${sm.contradicts_thesis.map(f => `<li>${esc(f)}</li>`).join('') || '<li class="na">None flagged</li>'}</ul></div>
      <div class="ev" style="margin-top:10px"><h3><span class="dot" style="background:${C.amber}"></span>Mixed or inconclusive</h3><ul class="list">${(sm.mixed || []).map(f => `<li>${esc(f)}</li>`).join('') || '<li class="na">None</li>'}</ul></div>
      <p class="note">${esc(sm.caveat)}</p></div>
  </div>
  <div class="section">${chartCard('ov_hist', 'Canadian risk index history vs. U.S. (expanding-window percentiles; revised data, not real-time vintages)', [], {})}</div>`;
};
PAGES.overview.after = () => {
  fetch('data/briefs/index.json').then(r => r.ok ? r.json() : []).then(ix => {
    const el = $('#ovBrief'); if (!el || !ix.length) return;
    el.innerHTML = `<span class="lbl">Daily brief · ${esc(longDate(ix[0].date))}</span><span>${esc(ix[0].lede)}</span><span class="go">Read →</span>`; el.hidden = false;
  }).catch(() => {});
  const tr = ['CA', 'US'].map(c => ({x: D.risk[c].history.dates, y: D.risk[c].history.composite, name: c === 'CA' ? 'Canada' : 'United States', type: 'scatter', mode: 'lines', line: {color: c === 'CA' ? C.ca : C.us, width: 2}}));
  const shapes = [20, 40, 60, 80].map(y => ({type: 'line', xref: 'paper', x0: 0, x1: 1, y0: y, y1: y, line: {color: '#2a3a58', width: 1, dash: 'dot'}})).concat(recessionShapes());
  Plotly.newPlot('ov_hist', tr, baseLayout({shapes, yaxis: {range: [0, 100], gridcolor: C.grid}}), CFG);
  $('#ov_hist').previousElementSibling.textContent = 'Sources: index built from the series on the Risk Index page · grey bands = NBER U.S. recessions';
};

const CA_CHARTS = [
  ['Rates & credit', [
    ['ca1', 'Policy rate, 5-year mortgage rate and GoC yields', ['ca_policy', 'ca_mort5', 'ca_gov2', 'ca_gov5', 'ca_gov10'], {legend: true, events: 'CA', start: '1990-01-01', ytitle: '%'}],
    ['ca2', 'Yield curve: 10-year minus 2-year GoC (pp)', ['ca_10y2y'], {hline: 0, start: '1990-01-01'}],
    ['ca3', 'Household and residential mortgage credit growth, y/y %', ['ca_rmcred_yoy', 'ca_hhcred_yoy'], {legend: true, hline: 0}],
    ['ca4', 'Real policy rate (policy minus CPI y/y)', ['ca_real_policy'], {hline: 0, events: 'CA'}],
    ['ca4b', 'Arrears: mortgages, credit cards and households 60+ days behind, %', ['ca_mort_arrears', 'ca_cc_arrears', 'ca_fin_stress'], {legend: true, names: ['Mortgages in arrears', 'Credit cards in arrears', 'Households 60+ days behind (any credit)']}],
  ]],
  ['Housing valuations & activity', [
    ['ca5', 'Real and nominal residential property prices (BIS, 2010=100)', ['ca_bis_real', 'ca_bis_nom'], {legend: true}],
    ['ca6', 'Price-to-income and price-to-rent (own long-run average = 100)', ['ca_ptoi', 'ca_ptr'], {legend: true, hline: 100}],
    ['ca7', 'New Housing Price Index (builders, Dec 2016=100)', ['ca_nhpi'], {}],
    ['ca8', 'Housing starts, SAAR (thousands) and per 1,000 residents', ['ca_starts', 'ca_starts_pc'], {legend: true, y2: ['ca_starts_pc'], y2title: 'per 1,000'}],
    ['ca9', 'Residential building permits, dwelling units (SA)', ['ca_permits_units'], {}],
    ['ca10', 'Real house price drawdown from peak, %', ['ca_real_dd', 'ca_nom_dd'], {legend: true, names: ['Real', 'Nominal']}],
  ]],
  ['Household balance sheets', [
    ['ca11', 'Household debt to disposable income and to GDP, %', ['ca_debt_di', 'ca_debt_gdp'], {legend: true}],
    ['ca12', 'Debt service ratios, % of disposable income', ['ca_dsr', 'ca_mdsr'], {legend: true}],
    ['ca13', 'Owners\' equity as % of real estate', ['ca_equity_re'], {}],
    ['ca14', 'Household credit, % of GDP (BIS)', ['ca_hh_credit_gdp'], {}],
  ]],
  ['Labour & macro', [
    ['ca15', 'Unemployment rate: Canada and Ontario, %', ['ca_unrate', 'on_unrate'], {legend: true}],
    ['ca16', 'Unemployment momentum gap (3m avg minus prior 12m low, pp)', ['ca_sahm'], {hline: 0.5}],
    ['ca17', 'Real GDP and real residential investment growth, y/y %', ['ca_gdp_yoy', 'ca_resinv_yoy'], {legend: true, hline: 0}],
    ['ca18', 'Residential investment share of GDP, %', ['ca_resinv_share'], {}],
    ['ca19', 'Inflation: CPI, CPI-trim, CPI-median, rent (y/y %)', ['ca_cpi_yoy', 'ca_cpi_trim', 'ca_cpi_median', 'ca_rent_yoy'], {legend: true, start: '1990-01-01'}],
    ['ca20', 'Population growth, y/y %', ['ca_pop_yoy'], {start: '1980-01-01'}],
  ]],
];
const US_CHARTS = [
  ['Valuations', [
    ['us1', 'Case-Shiller National and 20-City indices', ['us_cs_nat', 'us_cs20'], {legend: true, recessions: true}],
    ['us2', 'Real and nominal property prices (BIS, 2010=100)', ['us_bis_real', 'us_bis_nom'], {legend: true, recessions: true}],
    ['us3', 'Price-to-income and price-to-rent (own long-run average = 100)', ['us_ptoi', 'us_ptr'], {legend: true, hline: 100, recessions: true}],
    ['us4', 'Real Case-Shiller national, y/y %', ['us_cs_real_yoy'], {hline: 0, recessions: true}],
  ]],
  ['Demand & supply', [
    ['us5', 'New single-family home sales (thousands, SAAR)', ['us_new_sales'], {recessions: true}],
    ['us6', 'New homes for sale and months\' supply', ['us_new_inv', 'us_new_mos'], {legend: true, y2: ['us_new_mos'], y2title: 'months', recessions: true}],
    ['us7', 'Starts, permits, completions (thousands, SAAR)', ['us_starts', 'us_permits', 'us_completions'], {legend: true, recessions: true}],
    ['us8', 'Existing home sales (NAR, last ~13 months only on FRED)', ['us_exist_sales'], {}],
    ['us9', 'Homeownership and rental vacancy rates, %', ['us_homeown', 'us_rent_vac'], {legend: true, y2: ['us_rent_vac'], recessions: true}],
  ]],
  ['Credit & rates', [
    ['us10', 'Fed funds, 30-yr and 15-yr mortgage, 2-yr and 10-yr Treasury', ['us_policy', 'us_mort30', 'us_mort15', 'us_gov2', 'us_gov10'], {legend: true, recessions: true, start: '1971-01-01'}],
    ['us11', 'Yield curve: 10-year minus 2-year (pp)', ['us_10y2y'], {hline: 0, recessions: true}],
    ['us12', 'Single-family mortgage delinquency rate, commercial banks, %', ['us_delinq'], {recessions: true}],
    ['us13', 'Debt service ratios, % of disposable income', ['us_dsr', 'us_mdsr'], {legend: true, recessions: true}],
    ['us14', 'St. Louis Fed Financial Stress Index', ['us_fsi'], {hline: 0, recessions: true}],
    ['us15', 'Household credit, % of GDP (BIS)', ['us_hh_credit_gdp'], {recessions: true}],
  ]],
  ['Labour & macro', [
    ['us16', 'Unemployment rate and momentum gap', ['us_unrate', 'us_sahm'], {legend: true, y2: ['us_sahm'], recessions: true}],
    ['us17', 'Construction employment (thousands)', ['us_cons_emp'], {recessions: true}],
    ['us18', 'Real GDP and residential investment growth, y/y %', ['us_gdp_yoy', 'us_resinv_yoy'], {legend: true, hline: 0, recessions: true}],
    ['us19', 'Personal saving rate, %', ['us_saving'], {recessions: true}],
    ['us20', 'Initial jobless claims', ['us_claims'], {recessions: true, start: '2000-01-01'}],
  ]],
];
function chartsPage(title, intro, groups, kpis) {
  return `<div class="pagehead"><div><h1>${esc(title)}</h1><p>${esc(intro)}</p></div></div>
  ${kpis ? `<div class="grid kpis">${kpis.map(a => kpi(...a)).join('')}</div>` : ''}
  ${groups.map(([g, cs]) => `<div class="section"><h2>${esc(g)}</h2><div class="grid g2">${cs.map(c => chartCard(c[0], c[1], c[2], c[3])).join('')}</div></div>`).join('')}`;
}
function chartsAfter(groups) { groups.forEach(([, cs]) => cs.forEach(c => { if ($('#' + c[0])) lineChart(c[0], c[2], c[3]); })); }
PAGES.canada = () => chartsPage('Canadian Housing Market', 'National indicators from the Bank of Canada, Statistics Canada (including CMHC tables) and BIS. Amber dotted lines mark Bank of Canada policy-rate changes, detected from the rate series itself.', CA_CHARTS);
PAGES.canada.after = () => chartsAfter(CA_CHARTS);
PAGES.us = () => chartsPage('U.S. Housing Market', 'U.S. indicators via FRED. Grey bands are NBER recessions.', US_CHARTS, [
  ['us_cs_nat', 'Case-Shiller National HPI', {dec: 1}], ['us_mort30', '30-year mortgage rate', {unit: '%', noPct: true}],
  ['us_new_mos', 'Months\' supply, new homes', {noPct: true, dec: 1}], ['us_unrate', 'Unemployment rate', {unit: '%', noPct: true, dec: 1}],
  ['us_delinq', 'Mortgage delinquency rate', {unit: '%', noPct: true}], ['us_mdsr', 'Mortgage debt service ratio', {unit: '%', noPct: true}],
  ['us_starts', 'Housing starts (k, SAAR)', {dec: 0}], ['us_policy', 'Fed funds rate', {unit: '%', noPct: true}]]);
PAGES.us.after = () => chartsAfter(US_CHARTS);

// ---- comparison / overlay ----
const OVERLAY_SERIES = [
  ['real', 'Real house prices (BIS)', 'ca_bis_real', 'us_bis_real', 'peak100'],
  ['nom', 'Nominal house prices (BIS)', 'ca_bis_nom', 'us_bis_nom', 'peak100'],
  ['ptoi', 'Price-to-income index', 'ca_ptoi', 'us_ptoi', 'peak100'],
  ['ptr', 'Price-to-rent index', 'ca_ptr', 'us_ptr', 'peak100'],
  ['hhc', 'Household credit, % of GDP', 'ca_hh_credit_gdp', 'us_hh_credit_gdp', 'level'],
  ['ur', 'Unemployment rate, %', 'ca_unrate', 'us_unrate', 'level'],
  ['sahm', 'Unemployment momentum gap, pp', 'ca_sahm', 'us_sahm', 'level'],
  ['pol', 'Policy rate, %', 'ca_policy', 'us_policy', 'level'],
  ['rpol', 'Real policy rate, %', 'ca_real_policy', 'us_real_policy', 'level'],
  ['mdsr', 'Mortgage debt service ratio (definitions differ)', 'ca_mdsr', 'us_mdsr', 'level'],
  ['ri', 'Residential investment growth y/y', 'ca_resinv_yoy', 'us_resinv_yoy', 'level'],
  ['starts', 'Housing starts per 1,000 residents', 'ca_starts_pc', 'us_starts_pc', 'level'],
];
let ov = {sel: ['real'], caPeak: null, usPeak: null, before: 120, after: 120};
function monthsBetween(a, b) { const A = new Date(a), B = new Date(b); return (B.getUTCFullYear() - A.getUTCFullYear()) * 12 + B.getUTCMonth() - A.getUTCMonth(); }
function aligned(k, peak, mode) {
  const s = S(k); if (!s) return {x: [], y: []};
  let base = null; for (let i = 0; i < s.dates.length; i++) if (s.dates[i] <= peak) base = s.values[i];
  const x = [], y = [];
  s.dates.forEach((d, i) => { const m = monthsBetween(peak, d); if (m >= -ov.before && m <= ov.after) { x.push(m); y.push(mode === 'peak100' && base ? s.values[i] / base * 100 : s.values[i]); } });
  return {x, y};
}
PAGES.compare = () => {
  ov.caPeak = ov.caPeak || D.peaks.CA; ov.usPeak = ov.usPeak || D.peaks.US;
  const c = D.compare;
  const cls = v => v === 'less vulnerable' ? 'tag-less' : v === 'more vulnerable' ? 'tag-more' : v === 'similar' ? 'tag-similar' : 'tag-nc';
  return `<div class="pagehead"><div><h1>Canada vs. U.S. Housing Cycle Overlay</h1>
    <p>Peak-aligned comparison of the current Canadian cycle against the U.S. 2000s bubble. Month 0 is each country's national real house price peak, detected from BIS data (U.S. ${esc(ym(D.peaks.US))}, Canada ${esc(ym(D.peaks.CA))}). Similarity is descriptive, not a forecast.</p></div></div>
  <div class="panel">
    <div class="controls">
      <label>Canada reference date<input type="month" id="ovCa" value="${esc(ym(ov.caPeak))}"></label>
      <label>U.S. reference date<input type="month" id="ovUs" value="${esc(ym(ov.usPeak))}"></label>
      <label>Months before<input type="number" id="ovB" min="12" max="240" step="12" value="${ov.before}" style="width:90px"></label>
      <label>Months after<input type="number" id="ovA" min="12" max="240" step="12" value="${ov.after}" style="width:90px"></label>
      <button id="ovReset">Reset to detected peaks</button>
    </div>
    <div class="chips" id="ovChips">${OVERLAY_SERIES.map(o => `<button data-k="${o[0]}" class="${ov.sel.includes(o[0]) ? 'on' : ''}">${esc(o[1])}</button>`).join('')}</div>
    <div class="chart tall" id="ovChart"></div>
    <p class="note">Price series are rebased to 100 at each country's reference date; other series show levels. Dashed vertical line = month 0. Solid lines = Canada, dotted = U.S.</p>
  </div>
  <div class="section panel"><h2>Canada today vs. the U.S. around its housing peak</h2>
    <div class="sub">U.S. peak = ${esc(ym(c.us_peak))} (${esc(c.peak_series)}). Values are the latest observation at or before each date. Canada is ${c.stage_months} months past its own peak, so the "same stage" column shows the U.S. ${c.stage_months} months after its peak. Within ±10% of the U.S. value counts as similar; "vulnerable" follows each indicator's risk direction.</div>
    <div class="scroll"><table>
      <thead><tr><th>Indicator</th><th>Canada today</th><th>U.S. at peak</th><th>U.S. +12m</th><th>U.S. +24m</th><th>U.S. at same stage (+${c.stage_months}m)</th><th>vs. U.S. peak</th><th>vs. same stage</th><th>Comparability</th></tr></thead>
      <tbody>${c.rows.map(r => `<tr><td>${esc(r.label)}</td>
        <td class="n">${fmt(r.ca_today)}<br><span class="note">${esc(ym(r.ca_date))}</span></td>
        <td class="n">${fmt(r.us_peak)}<br><span class="note">${esc(ym(r.us_peak_date))}</span></td>
        <td class="n">${fmt(r.us_p12)}</td><td class="n">${fmt(r.us_p24)}</td><td class="n">${fmt(r.us_stage)}<br><span class="note">${esc(ym(r.us_stage_date))}</span></td>
        <td class="${cls(r.vs_peak)}">${esc(r.vs_peak)}</td><td class="${cls(r.vs_stage)}">${esc(r.vs_stage)}</td><td><span class="note">${esc(r.comparable)}: ${esc(r.note)}</span></td></tr>`).join('')}</tbody>
    </table></div></div>`;
};
PAGES.compare.after = () => {
  const draw = () => {
    const tr = [];
    ov.sel.forEach((k, i) => {
      const o = OVERLAY_SERIES.find(a => a[0] === k); const one = ov.sel.length === 1; const col = PALETTE[i % PALETTE.length];
      const a = aligned(o[2], ov.caPeak, o[4]), b = aligned(o[3], ov.usPeak, o[4]);
      tr.push({x: a.x, y: a.y, name: `Canada: ${o[1]}`, mode: 'lines', line: {color: one ? C.ca : col, width: 2.4}});
      tr.push({x: b.x, y: b.y, name: `U.S.: ${o[1]}`, mode: 'lines', line: {color: one ? C.us : col, width: 2, dash: 'dot'}});
    });
    Plotly.newPlot('ovChart', tr, baseLayout({xaxis: {title: {text: 'Months from reference date', font: {size: 11}}, gridcolor: C.grid, zeroline: false, dtick: 12},
      shapes: [{type: 'line', x0: 0, x1: 0, yref: 'paper', y0: 0, y1: 1, line: {color: '#8899b5', dash: 'dash', width: 1}}], hovermode: 'x'}), CFG);
  };
  draw();
  $('#ovChips').addEventListener('click', e => { const k = e.target.dataset?.k; if (!k) return; ov.sel = ov.sel.includes(k) ? ov.sel.filter(x => x !== k) : [...ov.sel, k]; if (!ov.sel.length) ov.sel = [k]; e.target.classList.toggle('on', ov.sel.includes(k)); draw(); });
  const upd = () => { ov.caPeak = ($('#ovCa').value || ym(D.peaks.CA)) + '-01'; ov.usPeak = ($('#ovUs').value || ym(D.peaks.US)) + '-01'; ov.before = +$('#ovB').value || 120; ov.after = +$('#ovA').value || 120; draw(); };
  ['#ovCa', '#ovUs', '#ovB', '#ovA'].forEach(s => $(s).addEventListener('change', upd));
  $('#ovReset').addEventListener('click', () => { ov.caPeak = D.peaks.CA; ov.usPeak = D.peaks.US; $('#ovCa').value = ym(D.peaks.CA); $('#ovUs').value = ym(D.peaks.US); draw(); });
};

// ---- risk index ----
let riskCountry = 'CA'; let customW = null;
function loadW() { try { return JSON.parse(localStorage.getItem('nahm_w_' + riskCountry)) || null; } catch (e) { return null; } }
PAGES.risk = () => {
  const r = D.risk[riskCountry]; customW = loadW() || Object.fromEntries(r.categories.map(c => [c.key, c.weight]));
  return `<div class="pagehead"><div><h1>Housing Bubble Risk Index</h1><p>A transparent composite of historical percentiles. It measures how unusual current conditions are relative to each country's own history; it is not a crash probability.</p></div>
    <div class="seg"><button id="rCA" class="${riskCountry === 'CA' ? 'on' : ''}">Canada</button><button id="rUS" class="${riskCountry === 'US' ? 'on' : ''}">United States</button></div></div>
  <div class="hero">${gauge(r, riskCountry === 'CA' ? 'Canada, official weights' : 'United States, official weights')}
    <div class="panel"><h3>Custom weights</h3><div class="sub">Adjust category weights. The custom score re-normalises over categories with data and is saved in this browser only.</div>
      <div id="wbox">${r.categories.map(c => `<div class="bars"><div class="row"><span>${esc(c.label)}</span><input type="range" min="0" max="50" step="1" value="${customW[c.key]}" data-k="${c.key}" ${c.score == null ? 'disabled' : ''}><span class="v" id="wv_${c.key}">${customW[c.key]}%</span></div></div>`).join('')}</div>
      <p style="margin:10px 0 0">Custom composite: <b class="num" id="customScore"></b> <button id="wReset" style="margin-left:8px">Reset weights</button></p></div></div>
  <div class="grid g2 section">
    <div class="panel"><h3>Category scores</h3>${catBars(r)}${r.categories.filter(c => c.note).map(c => `<p class="note"><b>${esc(c.label)}:</b> ${esc(c.note)}</p>`).join('')}</div>
    <div class="panel"><h3>Sub-indices</h3>${subBars(r)}${r.subindices.filter(s => s.note).map(s => `<p class="note">${esc(s.label)}: ${esc(s.note)}</p>`).join('')}</div>
  </div>
  <div class="section panel"><h2>Indicator contributions</h2><div class="sub">Score = expanding-window percentile of the indicator in its risk direction. Contribution = score × category weight ÷ number of indicators in the category, re-normalised by covered weight.</div>
    <div class="scroll"><table><thead><tr><th>Indicator</th><th>Category</th><th>Higher value means</th><th>Latest</th><th>Date</th><th>Score</th><th>Contribution</th></tr></thead><tbody id="contrib"></tbody></table></div></div>
  <div class="section">${chartCard('riskHist', 'Composite and category history', [], {tall: true})}</div>
  <div class="section panel"><h2>Methodology</h2><ul class="list">
    <li>Each indicator is scored by its historical percentile (0-100) using only data up to each date (expanding window, minimum 5 years of monthly or quarterly history). "Safe" indicators are inverted so that 100 always means more risk.</li>
    <li>Category score = average of its indicators; composite = weighted average of categories with data, re-normalised. Official weights: valuation 25, supply/demand 20, mortgage/credit 20, employment 15, price momentum 10, rental 10.</li>
    <li>The composite is not published for any month in which less than 60% of the weight has data. Confidence: high ≥85% coverage, medium ≥70%, low ≥60%.</li>
    <li>Quarterly data are treated as known from the quarter's last month and carried for at most 6 months; monthly data for at most 2 months. Older values count as missing, never as zero.</li>
    <li>Historical scores use today's revised data, not real-time vintages (ALFRED / StatCan vintages are planned for the backtesting phase), so past readings may look cleaner than they would have in real time.</li>
    <li>Canada's supply/demand category is currently empty because national resale sales and listings (CREA) are not available as a free feed. This lowers coverage and confidence instead of being filled with substitutes.</li>
    <li>Price momentum treats falling real prices as higher risk (cyclical deterioration), while valuation treats high price levels as higher risk (structural vulnerability). Both are reported separately in the sub-indices.</li>
  </ul></div>`;
};
PAGES.risk.after = () => {
  const r = D.risk[riskCountry];
  const recompute = () => {
    let num = 0, den = 0, tot = 0;
    r.categories.forEach(c => { tot += customW[c.key]; if (c.score != null) { num += c.score * customW[c.key]; den += customW[c.key]; } });
    const cov = tot ? den / tot : 0; const v = den && cov >= 0.6 ? num / den : null;
    $('#customScore').textContent = v == null ? `not published (coverage ${Math.round(cov * 100)}%)` : `${fmt(v, 1)} (coverage ${Math.round(cov * 100)}%)`;
    $('#customScore').style.color = riskColor(v);
    const ncat = {}; r.indicators.forEach(i => { if (i.status === 'ok' && i.score != null) ncat[i.category] = (ncat[i.category] || 0) + 1; });
    $('#contrib').innerHTML = r.indicators.map(i => {
      const cat = r.categories.find(c => c.key === i.category);
      const contrib = i.score != null && den ? i.score * customW[i.category] / ncat[i.category] / den : null;
      return `<tr><td>${esc(i.label)}</td><td>${esc(cat.label)}</td><td>${i.direction === 'safe' ? 'less risk' : i.direction === 'risk' ? 'more risk' : ''}</td>
      <td class="n">${i.status === 'ok' ? fmt(i.latest) : '<span class="na">missing</span>'}</td><td class="n">${esc(ym(i.latest_date))}</td>
      <td class="n" style="color:${riskColor(i.score)}">${i.score == null ? (i.stale ? 'stale' : 'n/a') : fmt(i.score, 0)}</td><td class="n">${contrib == null ? 'n/a' : fmt(contrib, 1)}</td></tr>`;
    }).join('');
  };
  $('#wbox').addEventListener('input', e => { const k = e.target.dataset.k; if (!k) return; customW[k] = +e.target.value; $('#wv_' + k).textContent = customW[k] + '%'; try { localStorage.setItem('nahm_w_' + riskCountry, JSON.stringify(customW)); } catch (er) {} recompute(); });
  $('#wReset').addEventListener('click', () => { try { localStorage.removeItem('nahm_w_' + riskCountry); } catch (er) {} render(); });
  $('#rCA').onclick = () => { riskCountry = 'CA'; render(); }; $('#rUS').onclick = () => { riskCountry = 'US'; render(); };
  recompute();
  const h = r.history; const tr = [{x: h.dates, y: h.composite, name: 'Composite', line: {color: '#fff', width: 2.6}}];
  r.categories.forEach((c, i) => tr.push({x: h.dates, y: r.category_history[c.key], name: c.label, line: {color: PALETTE[i], width: 1.2}, visible: c.score == null ? 'legendonly' : true}));
  Plotly.newPlot('riskHist', tr, baseLayout({yaxis: {range: [0, 100], gridcolor: C.grid}, shapes: riskCountry === 'US' ? recessionShapes() : []}), CFG);
  $('#riskHist').previousElementSibling.textContent = `Coverage-weighted; months below 60% coverage omitted. ${riskCountry === 'US' ? 'Grey bands = NBER recessions.' : ''}`;
};

// ---- explorer ----
let ex = {keys: ['ca_bis_real', 'us_bis_real'], mode: 'index', base: '2000-01-01', start: '1990-01-01', end: ''};
PAGES.explorer = () => {
  const opts = Object.values(D.series).sort((a, b) => (a.meta.country + a.meta.name).localeCompare(b.meta.country + b.meta.name)).map(s => `<option value="${esc(s.meta.key)}">${esc(s.meta.country)} · ${esc(s.meta.name)}</option>`).join('');
  return `<div class="pagehead"><div><h1>Chart Explorer</h1><p>Overlay any series, apply transformations, set the date range and export the result as CSV or PNG (camera icon on the chart).</p></div></div>
  <div class="panel"><div class="controls">
    <label>Add series<select id="exAdd"><option value="">Choose…</option>${opts}</select></label>
    <label>Transformation<select id="exMode">${MODES.map(m => `<option value="${m[0]}" ${m[0] === ex.mode ? 'selected' : ''}>${m[1]}</option>`).join('')}</select></label>
    <label>Index base date<input type="month" id="exBase" value="${ym(ex.base)}"></label>
    <label>From<input type="month" id="exStart" value="${ym(ex.start)}"></label>
    <label>To<input type="month" id="exEnd" value="${ym(ex.end)}"></label>
    <label>&nbsp;<button id="exCsv">Export CSV</button></label>
  </div><div class="chips" id="exChips"></div><div class="chart tall" id="exChart"></div><p class="note" id="exNote"></p></div>`;
};
PAGES.explorer.after = () => {
  const draw = () => {
    $('#exChips').innerHTML = ex.keys.map(k => `<button data-k="${esc(k)}" title="Remove">${esc(S(k).meta.name)} ✕</button>`).join('');
    const tr = ex.keys.map((k, i) => { const t = transform(k, ex.mode, ex.base); return {x: t.x, y: t.y, name: S(k).meta.name, mode: 'lines', line: {color: PALETTE[i % PALETTE.length], width: 1.8}}; });
    const anyUS = ex.keys.some(k => S(k).meta.country === 'US');
    Plotly.newPlot('exChart', tr, baseLayout({xaxis: {gridcolor: C.grid, range: [ex.start || null, ex.end || null].some(Boolean) ? [ex.start || '1950-01-01', ex.end || new Date().toISOString().slice(0, 10)] : undefined}, shapes: anyUS ? recessionShapes() : []}), CFG);
    $('#exNote').textContent = ex.keys.map(k => { const m = S(k).meta; return `${m.name}: ${m.units}, ${m.sa}, ${m.derived ? 'derived' : m.source + ' ' + m.sid}`; }).join(' | ');
  };
  draw();
  $('#exAdd').onchange = e => { const k = e.target.value; if (k && !ex.keys.includes(k)) ex.keys.push(k); e.target.value = ''; draw(); };
  $('#exChips').onclick = e => { const k = e.target.dataset?.k; if (!k) return; ex.keys = ex.keys.filter(x => x !== k); draw(); };
  $('#exMode').onchange = e => { ex.mode = e.target.value; draw(); };
  $('#exBase').onchange = e => { ex.base = e.target.value + '-01'; draw(); };
  $('#exStart').onchange = e => { ex.start = e.target.value ? e.target.value + '-01' : ''; draw(); };
  $('#exEnd').onchange = e => { ex.end = e.target.value ? e.target.value + '-28' : ''; draw(); };
  $('#exCsv').onclick = () => {
    const cols = ex.keys.map(k => [k, transform(k, ex.mode, ex.base)]); const dates = [...new Set(cols.flatMap(([, t]) => t.x))].sort();
    const maps = cols.map(([, t]) => Object.fromEntries(t.x.map((d, i) => [d, t.y[i]])));
    const csv = ['date,' + ex.keys.join(','), ...dates.map(d => d + ',' + maps.map(m => m[d] ?? '').join(','))].join('\n');
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], {type: 'text/csv'})); a.download = `nahm_${ex.mode}.csv`; a.click();
  };
};

// ---- mortgage stress calculator ----
function pmt(P, ratePct, years) { const n = Math.round(years * 12); if (n <= 0) return 0; if (!ratePct) return P / n; const r = Math.pow(1 + ratePct / 200, 1 / 6) - 1; return P * r / (1 - Math.pow(1 + r, -n)); }
function balanceAfter(P, ratePct, years, months) { const r = ratePct ? Math.pow(1 + ratePct / 200, 1 / 6) - 1 : 0; const p = pmt(P, ratePct, years); let b = P; for (let i = 0; i < months; i++) b = b * (1 + r) - p; return Math.max(b, 0); }
PAGES.stress = () => {
  const m5 = S('ca_mort5')?.stats; const g5 = S('ca_gov5')?.stats;
  const F = [['P', 'Original mortgage principal ($)', 600000, 1000], ['r0', 'Existing mortgage rate (%)', 1.99, 0.01], ['r1', 'Renewal mortgage rate (%)', 4.5, 0.01], ['A', 'Original amortization (years)', 25, 1], ['T', 'Years elapsed at renewal', 5, 1], ['I', 'Gross household income ($/yr)', 160000, 1000], ['V', 'Current property value ($)', 900000, 1000], ['D', 'Hypothetical price decline (%)', 15, 1]];
  return `<div class="pagehead"><div><h1>Mortgage Renewal Stress Test</h1><p>Payment shock at renewal for a Canadian fixed-rate mortgage (semi-annual compounding, as required for Canadian fixed-rate mortgages). Hypothetical scenario, not a forecast.</p></div></div>
  <div class="calc"><div class="panel"><form id="calcF">${F.map(f => `<label for="c_${f[0]}">${esc(f[1])}<input id="c_${f[0]}" type="number" step="${f[3]}" value="${f[2]}"></label>`).join('')}</form>
    <p class="note">Reference: latest posted 5-year conventional rate ${fmt(m5?.latest)}% (${esc(ym(m5?.latest_date))}); GoC 5-year yield ${fmt(g5?.latest)}%. Posted rates exceed typical contract rates.</p></div>
    <div class="panel"><div class="outgrid" id="calcOut"></div><div class="chart" id="calcChart" style="height:280px"></div></div></div>`;
};
PAGES.stress.after = () => {
  const run = () => {
    const g = k => +$('#c_' + k).value || 0; const P = g('P'), r0 = g('r0'), r1 = g('r1'), A = g('A'), T = g('T'), I = g('I'), V = g('V'), Dd = g('D');
    const p0 = pmt(P, r0, A); const bal = balanceAfter(P, r0, A, Math.round(T * 12)); const rem = Math.max(A - T, 1); const p1 = pmt(bal, r1, rem);
    const V2 = V * (1 - Dd / 100); const eq = V2 - bal; const ltv = V2 ? bal / V2 * 100 : null;
    const out = [['Current monthly payment', '$' + fmt(p0, 0)], ['Balance at renewal', '$' + fmt(bal, 0)], ['New monthly payment', '$' + fmt(p1, 0)], ['Payment increase', sgn((p1 / p0 - 1) * 100, 1, '%')], ['Payment-to-income, before', fmt(p0 * 12 / I * 100, 1) + '%'], ['Payment-to-income, after', fmt(p1 * 12 / I * 100, 1) + '%'], ['Property value after decline', '$' + fmt(V2, 0)], ['Remaining home equity', '$' + fmt(eq, 0)], ['Loan-to-value', fmt(ltv, 1) + '%'], ['Negative equity', eq < 0 ? '$' + fmt(-eq, 0) : 'none']];
    $('#calcOut').innerHTML = out.map(([a, b], i) => `<div class="out"><span>${esc(a)}</span><b style="${(i === 3 && p1 > p0 * 1.2) || (i === 9 && eq < 0) ? 'color:' + C.red : ''}">${esc(b)}</b></div>`).join('');
    const rates = []; for (let x = 1; x <= 8.001; x += 0.25) rates.push(+x.toFixed(2));
    Plotly.newPlot('calcChart', [{x: rates, y: rates.map(x => pmt(bal, x, rem) * 12 / I * 100), name: 'Payment-to-income at renewal', line: {color: C.accent}},
      {x: [r1], y: [p1 * 12 / I * 100], mode: 'markers', marker: {color: C.red, size: 10}, name: 'Selected renewal rate'}],
      baseLayout({xaxis: {title: {text: 'Renewal rate, %', font: {size: 11}}, gridcolor: C.grid}, yaxis: {title: {text: 'Mortgage payment / gross income, %', font: {size: 11}}, gridcolor: C.grid}, hovermode: 'x'}), CFG);
  };
  $('#calcF').addEventListener('input', run); run();
};

// ---- sources & health ----
PAGES.sources = () => `<div class="pagehead"><div><h1>Data Sources & Methodology</h1><p>Every series, its official identifier, the title the source itself returns, coverage, latest observation and licence. Identifiers were verified against each API when first integrated; the pipeline re-reads source titles on each run.</p></div></div>
  <div class="panel scroll"><table><thead><tr><th>Indicator</th><th>Source / identifier</th><th>Source title / vector</th><th>Freq</th><th>Units</th><th>SA</th><th>Start</th><th>Latest</th><th>Retrieved</th><th>Quality</th></tr></thead>
  <tbody>${D.registry.map(r => `<tr><td>${esc(r.name)}<br><span class="note">${esc(r.country)} · ${esc(r.group)}${r.notes ? ' · ' + esc(r.notes) : ''}</span></td>
    <td><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.sid)}</a><br><span class="note">${esc(r.source)}</span></td>
    <td><span class="note">${esc(r.source_title || '')}${r.vector ? ' (' + esc(r.vector) + ')' : ''}</span></td>
    <td>${esc(r.freq)}</td><td>${esc(r.units)}</td><td>${esc(r.sa)}</td><td class="n">${esc(r.start)}</td><td class="n">${esc(r.latest)}${r.release ? '<br><span class="note">released ' + esc(r.release.slice(0, 10)) + '</span>' : ''}</td>
    <td class="n">${esc((r.last_success || '').slice(0, 10))}</td><td class="${r.quality === 'ok' ? 'up' : r.quality === 'stale' ? 'down' : ''}">${esc(r.quality)}</td></tr>`).join('')}</tbody></table>
  <p class="note">Licences: Bank of Canada terms (bankofcanada.ca/terms), Statistics Canada Open Licence, FRED terms of use with underlying copyright (S&P CoreLogic Case-Shiller, NAR and BIS series are redistributed by FRED under their own terms). Derived series are listed on each chart and in the Chart Explorer.</p></div>`;
PAGES.health = () => {
  const h = D.health;
  return `<div class="pagehead"><div><h1>System Health</h1><p>Last refresh ${esc(h.run_time)} UTC · ${esc(h.next_refresh)}</p></div></div>
  <div class="grid g4">
    <div class="panel"><h3>Series retrieved</h3><div class="gauge"><div class="big" style="font-size:40px">${h.series_ok}/${h.series_total}</div></div></div>
    <div class="panel"><h3>Failed connections</h3><div class="gauge"><div class="big" style="font-size:40px;color:${h.failed.length ? C.red : C.green}">${h.failed.length}</div></div></div>
    <div class="panel"><h3>Stale indicators</h3><div class="gauge"><div class="big" style="font-size:40px;color:${h.stale.length ? C.amber : C.green}">${h.stale.length}</div></div></div>
    <div class="panel"><h3>New obs / revisions this run</h3><div class="gauge"><div class="big" style="font-size:40px">${h.new_obs} / ${h.revisions}</div></div></div>
  </div>
  <div class="grid g2 section">
    <div class="panel"><h3>Failures</h3>${h.failed.length ? `<ul class="list">${h.failed.map(f => `<li><b>${esc(f.key)}</b>: ${esc(f.error)}</li>`).join('')}</ul>` : '<p class="note">None. Every source responded.</p>'}</div>
    <div class="panel"><h3>Validation warnings</h3>${h.warnings.length ? `<ul class="list">${h.warnings.map(w => `<li><b>${esc(w.key)}</b>: ${esc(w.issues.join('; '))}</li>`).join('')}</ul>` : '<p class="note">None.</p>'}</div>
  </div>
  <div class="section panel scroll"><h3>Per-series status</h3><table><thead><tr><th>Series</th><th>Source</th><th>OK</th><th>Observations</th><th>First</th><th>Last</th><th>New</th><th>Revised</th></tr></thead>
  <tbody>${h.status.map(s => `<tr><td>${esc(s.name)}</td><td>${esc(s.sid)}</td><td class="${s.ok ? 'up' : 'down'}">${s.ok ? 'yes' : 'no'}</td><td class="n">${s.n_obs ?? ''}</td><td class="n">${esc(s.first_obs || '')}</td><td class="n">${esc(s.last_obs || '')}</td><td class="n">${s.new_obs}</td><td class="n">${s.revisions}</td></tr>`).join('')}</tbody></table></div>
  <div class="section panel"><h3>Recent data revisions</h3>${h.recent_revisions.length ? `<div class="scroll"><table><thead><tr><th>Detected</th><th>Series</th><th>Period</th><th>Old</th><th>New</th></tr></thead><tbody>${h.recent_revisions.slice().reverse().map(r => `<tr><td>${esc(r.detected)}</td><td>${esc(r.series)}</td><td>${esc(r.ref_date)}</td><td class="n">${fmt(r.old, 3)}</td><td class="n">${fmt(r.new, 3)}</td></tr>`).join('')}</tbody></table></div>` : '<p class="note">No revisions detected yet. Revisions are logged from the second daily run onward.</p>'}</div>`;
};

PAGES.checklist = () => {
  const L = (cls, items) => `<ul class="check">${items.map(i => `<li class="${cls}">${esc(i)}</li>`).join('')}</ul>`;
  return `<div class="pagehead"><div><h1>Development Checklist</h1><p>What works today, what is next, and the known limits of the data.</p></div></div>
  <div class="grid g2">
    <div class="panel"><h2>Completed</h2>${L('done', [
      'Phase 1: automated retrieval from Bank of Canada Valet, Statistics Canada WDS and FRED, data registry, revision log, validation, KPI cards, chart libraries, risk index, Canada vs. U.S. overlay, chart explorer, mortgage stress test, system health, daily GitHub Actions refresh and Pages deployment',
      `Phase 2: ${D.health.series_total} official series and ${Object.values(D.series).filter(s => s.meta.derived).length} derived indicators`,
      'Phase 2: CMHC supply (starts by type, completions, under construction, unsold completed inventory, absorptions, months of unsold new inventory)',
      'Phase 2: rental market (CMHC vacancy and average rents by metro, StatCan asking vs. paid rents, rent inflation, price-to-rent)',
      'Phase 2: regional markets for 4 provinces and 6 metros with percentile-shaded heatmap and regional breadth indicator',
      `Phase 2: Government Intervention Tracker with ${(D.policies.items || []).length} officially verified measures (incl. Budget 2026 proposals), expiry countdowns, policy markers on charts and before/after event windows with controls`,
      'Phase 2: TransUnion mortgage, credit-card and household arrears (Bank of Canada Financial Vulnerability Indicators)',
      'Phase 2: rental property cash-flow and yield calculator',
      'Daily Market Brief: rule-based commentary regenerated after each refresh, with a dated archive and new-release/revision log',
      'Risk index supply/demand category now populated from CMHC new-home inventory; rental category adds vacancy',
    ])}</div>
    <div class="panel"><h2>Outstanding</h2>${L('todo', [
      'CREA resale data (sales, new listings, SNLR, months of inventory, MLS HPI): needs CREA written consent for public display; private manual-import option possible',
      'BILD/Altus new-home and pre-construction sales, Urbanation condo data, TRREB GTA data: licensed, need permission',
      'OSB consumer insolvencies, OSFI/bank quarterly disclosures, chartered-bank insured vs. uninsured mortgages, mortgage renewal wall',
      'Phase 3: Housing Bubble Similarity Index, Time Machine with ALFRED vintages, leading-indicator sequencing, backtests, valuation gap model, banking monitor, structural-differences module, scenario analysis',
      'Phase 4: monthly PDF research report, email alerts, release calendar, AI commentary',
    ])}</div>
    <div class="panel"><h2>Data limitations</h2>${L('lim', [
      'CREA terms prohibit publishing MLS statistics or HPI in charts without prior written consent, so Canadian resale activity is absent. The supply/demand score reflects new-home inventory only.',
      'Canadian national price level uses BIS residential property prices (quarterly); StatCan NHPI covers new homes only.',
      'CMHC completions and units under construction are only still published for CMAs (StatCan stopped the all-areas and provincial series in Dec 2022).',
      'Asking and paid rents are StatCan experimental estimates from 2019; there is no all-CMA paid-rent aggregate.',
      'CMHC vacancy and average rents are annual (October survey), so they lag by up to a year.',
      'Mortgage arrears (TransUnion) begin in 2015, so their percentiles rest on a short history.',
      'NAR existing-home sales on FRED cover only the latest ~13 months.',
      'Event windows around policies are descriptive; they cannot separate policy effects from rate cuts, unemployment and population changes.',
      'Risk index history uses revised data, not real-time vintages.',
    ])}</div>
    <div class="panel"><h2>Operational notes</h2>${L('op', [
      'Pipeline: python pipeline/build.py fetches all sources and rebuilds site/data/dashboard.json.',
      'Failures keep the last good data and appear on the System Health page; nothing is zero-filled.',
      'No API keys are required for Phase 1. A free FRED API key would add series metadata and ALFRED vintages later.',
    ])}</div>
  </div>`;
};


// ================= Phase 2 pages =================
const REG = [['ca','Canada'],['on','Ontario'],['qc','Quebec'],['ab','Alberta'],['bc','British Columbia'],['tor','Toronto'],['van','Vancouver'],['mtl','Montréal'],['cgy','Calgary'],['edm','Edmonton'],['ott','Ottawa-Gatineau']];
const METROS = REG.filter(r => ['tor','van','mtl','cgy','edm','ott'].includes(r[0]));
const SUPPLY_CHARTS = [
  ['Construction pipeline', [
    ['sp1', 'Housing starts, SAAR (thousands), with policy effective dates', ['ca_starts'], {policy: true, start: '2000-01-01'}],
    ['sp2', 'All CMAs: 12-month completions vs. 12-month starts', ['r_ca_compl_12m', 'r_ca_start_12m'], {legend: true, names: ['Completions, 12-mo total (CMAs)', 'Starts, 12-mo total (Canada, centres 10k+)']}],
    ['sp3', 'Units under construction, all CMAs', ['r_ca_under'], {}],
    ['sp4', 'Starts by type, Canada (12-month totals)', ['ca_starts_single', 'ca_starts_multi'], {legend: true, mode: 'ma12', names: ['Single-detached (12m avg)', 'Multiples (12m avg)']}],
  ]],
  ['Unsold new inventory', [
    ['sp5', 'Months of unsold new inventory: all CMAs and major metros', ['r_ca_mos_new', 'r_tor_mos_new', 'r_van_mos_new', 'r_cgy_mos_new', 'r_edm_mos_new', 'r_mtl_mos_new', 'r_ott_mos_new'], {legend: true, start: '1995-01-01', policy: true}],
    ['sp6', 'Unabsorbed newly completed units, all CMAs', ['r_ca_unabs', 'ca_unocc_new'], {legend: true, names: ['Unabsorbed (completed, unsold)', 'Newly completed and unoccupied']}],
    ['sp7', 'Toronto: unsold completed new homes and absorptions', ['r_tor_unabs', 'r_tor_absorb'], {legend: true, policy: true, start: '2010-01-01'}],
    ['sp8', 'Housing starts per 1,000 residents vs. population growth', ['ca_starts_pc', 'ca_pop_yoy'], {legend: true, y2: ['ca_pop_yoy'], y2title: 'pop. growth %', start: '1990-01-01'}],
  ]],
];
PAGES.supply = () => chartsPage('Housing Supply', 'CMHC starts, completions, units under construction and newly completed but unsold inventory (via Statistics Canada). Purple dotted lines mark the effective dates of tracked government interventions. Months of unsold inventory = unabsorbed completed units divided by average monthly absorptions over the past year.', SUPPLY_CHARTS, [
  ['ca_starts', 'Housing starts (SAAR)', {units: 'k', dec: 1}], ['r_ca_compl_12m', 'Completions, last 12 months (CMAs)', {dec: 0}],
  ['r_ca_under', 'Under construction (CMAs)', {dec: 0}], ['r_ca_unabs', 'Unsold completed new homes (CMAs)', {dec: 0}],
  ['r_ca_mos_new', 'Months of unsold new inventory (CMAs)', {noPct: true, dec: 1}], ['r_tor_unabs', 'Unsold completed new homes, Toronto', {dec: 0}]]);
PAGES.supply.after = () => chartsAfter(SUPPLY_CHARTS);

const RENT_CHARTS = [
  ['Vacancy and rents', [
    ['rt1', 'Rental vacancy rate, purpose-built apartments (October survey), %', ['r_ca_vacancy', 'r_tor_vacancy', 'r_van_vacancy', 'r_mtl_vacancy', 'r_cgy_vacancy', 'r_edm_vacancy', 'r_ott_vacancy'], {legend: true, start: '1990-01-01'}],
    ['rt2', 'Average 2-bedroom rent, existing tenants (October survey), $', ['r_tor_rent2', 'r_van_rent2', 'r_mtl_rent2', 'r_cgy_rent2', 'r_edm_rent2', 'r_ott_rent2'], {legend: true}],
    ['rt3', 'Asking vs. paid rent, 2-bedroom apartment, Toronto and Vancouver ($)', ['r_tor_ask2', 'r_tor_paid2', 'r_van_ask2', 'r_van_paid2'], {legend: true}],
    ['rt4', 'Asking rent y/y, 2-bedroom apartment, % (new listings)', ['r_ca_ask2_yoy', 'r_tor_ask2_yoy', 'r_van_ask2_yoy', 'r_cgy_ask2_yoy', 'r_mtl_ask2_yoy'], {legend: true, hline: 0}],
  ]],
  ['Rents vs. prices', [
    ['rt5', 'CPI rent inflation, Canada, y/y %', ['ca_rent_yoy'], {hline: 0, start: '1990-01-01'}],
    ['rt6', 'Price-to-rent index (BIS prices / CPI rent, long-run avg = 100)', ['ca_ptr'], {hline: 100}],
  ]],
];
PAGES.rental = () => chartsPage('Rental Market', 'CMHC Rental Market Survey (annual, October) for vacancy and existing-tenant rents; Statistics Canada experimental asking and paid rents from listings (quarterly, from 2019). Asking rents show the market for new tenancies; paid rents show what sitting tenants pay.', RENT_CHARTS, [
  ['r_ca_vacancy', 'Vacancy rate, all CMAs', {unit: '%', noPct: true, dec: 1}], ['r_tor_vacancy', 'Vacancy rate, Toronto', {unit: '%', noPct: true, dec: 1}],
  ['r_ca_ask2', 'Asking rent, 2-bed apt, all CMAs', {dec: 0}], ['r_tor_ask2', 'Asking rent, 2-bed apt, Toronto', {dec: 0}],
  ['ca_rent_yoy', 'CPI rent, y/y', {unit: '%', noPct: true, dec: 1}], ['ca_ptr', 'Price-to-rent index', {dec: 1}]]) +
  `<p class="note">Rent-to-income by metro and CMHC purpose-built rental completions are not yet available as free time series; see the checklist. Use the <a href="#invest">Rental Property Calculator</a> for cash-flow and yield.</p>`;
PAGES.rental.after = () => chartsAfter(RENT_CHARTS);

// ---- regional ----
let regSel = 'tor';
const HEAT = [
  ['r_{}_nhpi_yoy', 'New home prices y/y %', 'safe', 1],
  ['r_{}_nhpi_dd', 'New home prices % from peak', 'safe', 1],
  ['r_{}_unrate', 'Unemployment %', 'risk', 1],
  ['r_{}_ur_chg12', 'Unemployment 12m chg pp', 'risk', 1],
  ['r_{}_start_12m_yoy', 'Starts 12m total y/y %', null, 1],
  ['r_{}_mos_new', 'Months unsold new inventory', 'risk', 1],
  ['r_{}_unabs_yoy', 'Unsold inventory y/y %', 'risk', 0],
  ['r_{}_vacancy', 'Rental vacancy %', 'risk', 1],
  ['r_{}_ask2_yoy', 'Asking rent y/y %', 'safe', 1],
];
function heatCell(k, dir, dec) {
  const s = S(k); if (!s || !s.stats) return '<td class="n na">n/a</td>';
  if (s.meta.latest_gap) return `<td class="n na" title="${esc(s.meta.name)} · ${esc(ym(s.meta.latest_gap))} · comparison period missing in the source">n/a</td>`;
  const st = s.stats; const p = st.percentile; const col = pctColor(p, dir);
  const bg = dir && p != null ? `background:color-mix(in srgb, ${col} ${Math.round(Math.abs((dir === 'risk' ? p : 100 - p) - 50) * 0.7)}%, transparent)` : '';
  return `<td class="n" style="${bg}" title="${esc(s.meta.name)} · ${esc(ym(st.latest_date))} · percentile ${fmt(p, 0)}">${fmt(st.latest, dec)}</td>`;
}
PAGES.regional = () => {
  const B = D.breadth || {};
  return `<div class="pagehead"><div><h1>Regional Markets</h1><p>Provinces and major metros. Cells are shaded by each series' historical percentile in its risk direction (red = historically weak/risky, green = historically strong). Provincial and metro values are never shown as national data.</p></div></div>
  <div class="panel scroll"><table><thead><tr><th>Region</th>${HEAT.map(h => `<th>${esc(h[1])}</th>`).join('')}</tr></thead>
  <tbody>${REG.map(([c, n]) => `<tr><td><a href="#regional" data-r="${c}" class="regpick">${esc(n)}${c === 'ca' ? ' <span class="note">(CMAs for inventory/vacancy)</span>' : ''}</a></td>${HEAT.map(h => heatCell(h[0].replace('{}', c), h[2], h[3])).join('')}</tr>`).join('')}</tbody></table>
  <p class="note">New home prices are the StatCan New Housing Price Index (builders' prices), not resale prices. Unemployment is a 3-month moving average. Vacancy is the latest October CMHC survey. Ottawa NHPI is the Ontario part only.</p></div>
  <div class="section panel"><h2>Housing market breadth</h2><div class="sub">Share of the 10 provinces and metros showing each kind of weakness. Rising breadth means weakness is spreading rather than isolated.</div>
    <div class="grid g4" style="margin-bottom:8px">${Object.values(B).map(b => `<div class="out"><span>${esc(b.label)}</span><b>${fmt(b.values[b.values.length - 1], 0)}%</b><span>${esc(b.latest_date)} · ${Object.values(b.latest_flags).filter(f => f != null).length} of ${b.regions} regions</span></div>`).join('')}</div>
    <div class="chart" id="breadthChart"></div></div>
  <div class="section"><div class="pagehead"><h2>Region detail</h2><select id="regSel">${REG.map(([c, n]) => `<option value="${c}" ${c === regSel ? 'selected' : ''}>${esc(n)}</option>`).join('')}</select></div>
    <div class="grid g2" id="regCharts"></div></div>`;
};
PAGES.regional.after = () => {
  const B = D.breadth || {};
  Plotly.newPlot('breadthChart', Object.values(B).map((b, i) => ({x: b.dates, y: b.values, name: b.label, mode: 'lines', line: {color: PALETTE[i], width: 1.8}})), baseLayout({yaxis: {range: [0, 100], gridcolor: C.grid, title: {text: '% of regions', font: {size: 11}}}, xaxis: {gridcolor: C.grid, range: ['2005-01-01', new Date().toISOString().slice(0, 10)]}}), CFG);
  const draw = () => {
    const c = regSel, n = REG.find(r => r[0] === c)[1];
    const defs = [
      [`rc1`, `New Housing Price Index, ${n}`, [`r_${c}_nhpi`], {policy: c === 'on' || c === 'tor' || c === 'ott'}],
      [`rc2`, `Unemployment rate (3-month avg), ${n}`, [`r_${c}_unrate`], {}],
      [`rc3`, `Housing starts, 12-month total, ${n}`, [`r_${c}_start_12m`], {policy: c === 'on' || c === 'tor'}],
      [`rc4`, `Completions and under construction, ${n}`, [`r_${c}_compl_12m`, `r_${c}_under`], {legend: true}],
      [`rc5`, `Months of unsold new inventory, ${n}`, [`r_${c}_mos_new`], {policy: c === 'tor' || c === 'ott'}],
      [`rc6`, `Rental vacancy (%) and asking rent y/y (%), ${n}`, [`r_${c}_vacancy`, `r_${c}_ask2_yoy`], {legend: true, hline: 0}],
    ].filter(d => d[2].some(k => S(k)));
    $('#regCharts').innerHTML = defs.map(d => chartCard(d[0], d[1], d[2], d[3])).join('') || '<p class="note">No series for this region.</p>';
    defs.forEach(d => lineChart(d[0], d[2].filter(k => S(k)), d[3]));
  };
  draw();
  $('#regSel').onchange = e => { regSel = e.target.value; draw(); };
  document.querySelectorAll('.regpick').forEach(a => a.onclick = ev => { ev.preventDefault(); regSel = a.dataset.r; $('#regSel').value = regSel; draw(); $('#regSel').scrollIntoView({behavior: 'smooth'}); });
};

// ---- government intervention tracker ----
let polSel = 'fthb_gst_rebate';
const daysUntil = d => Math.round((new Date(d) - new Date()) / 864e5);
PAGES.policy = () => {
  const P = D.policies; const items = P.items.slice().sort((a, b) => (a.effective || a.announced || '').localeCompare(b.effective || b.announced || ''));
  const upcoming = items.filter(p => p.expires && daysUntil(p.expires) > 0).sort((a, b) => a.expires.localeCompare(b.expires));
  const sel = items.find(p => p.id === polSel) || items[0]; const st = P.study.find(s => s.id === sel.id);
  const boc = (D.events || []).filter(e => !e.kind);
  return `<div class="pagehead"><div><h1>Government Intervention Tracker</h1><p>${esc(P.note)}</p></div></div>
  <div class="grid g3">${upcoming.map(p => `<div class="out"><span>Expiry countdown</span><b style="color:${daysUntil(p.expires) < 180 ? C.amber : C.ink}">${daysUntil(p.expires)} days</b><span>${esc(p.name)} · ${esc(p.expires)}</span></div>`).join('')}
    <div class="out"><span>Bank of Canada rate changes detected since 2010</span><b>${boc.length}</b><span>latest: ${esc(boc.length ? boc[boc.length - 1].label + ' (' + boc[boc.length - 1].date + ')' : 'n/a')}</span></div></div>
  <div class="section panel scroll"><h2>Policy timeline</h2><table><thead><tr><th>Measure</th><th>Type</th><th>Jurisdiction</th><th>Announced</th><th>Effective</th><th>Expires</th><th>Verification</th></tr></thead>
    <tbody>${items.map(p => `<tr><td><a href="#policy" class="polpick" data-p="${esc(p.id)}">${esc(p.name)}</a></td><td>${esc(p.type)}</td><td>${esc(p.jurisdiction)}</td><td class="n">${esc(p.announced || '—')}</td><td class="n">${esc(p.effective || '—')}</td><td class="n">${esc(p.expires || '—')}</td><td><span class="note">${esc(p.verification)}</span></td></tr>`).join('')}</tbody></table></div>
  <div class="grid g2 section">
    <div class="panel"><h2>${esc(sel.name)}</h2>
      <dl class="kv">
      ${[['Jurisdiction', sel.jurisdiction], ['Geography', sel.geography], ['Type', sel.type], ['Announced', sel.announced], ['Legislative status', sel.legislated], ['Effective', sel.effective], ['Expires', sel.expires], ['Eligibility', sel.eligibility], ['Maximum benefit', sel.max_benefit], ['Estimated fiscal cost', sel.fiscal_cost], ['Stated objective', sel.objective], ['Status', sel.status]].map(([a, b]) => `<dt>${esc(a)}</dt><dd>${esc(b || 'not stated in official source read')}</dd>`).join('')}
      </dl>
      <p class="note">Official sources: ${sel.sources.map(u => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(u.replace(/^https?:\/\//, '').slice(0, 60))}…</a>`).join(' · ')}</p></div>
    <div class="panel"><h2>Before and after the effective date</h2><div class="sub">Readings around ${esc(sel.effective || 'n/a')}. Housing series are y/y % changes (removes ordinary seasonality); controls are levels. Blank = not yet observed. Descriptive only: rate cuts, unemployment and population growth changed at the same time, so differences are not causal estimates.</div>
      ${st ? `<div class="scroll"><table><thead><tr><th>Indicator</th>${st.offsets.map(o => `<th class="n">${o > 0 ? '+' : ''}${o}m</th>`).join('')}</tr></thead><tbody>${st.rows.map(r => `<tr><td>${esc(r.label)}</td>${r.values.map((v, i) => `<td class="n" style="${st.offsets[i] === 0 ? 'border-left:1px solid #33456a' : ''}">${v == null ? '' : fmt(v, 1)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>` : '<p class="note">No effective date recorded, so no event window.</p>'}
    </div></div>
  <div class="section">${chartCard('polChart', 'Ontario & Toronto new-home market with policy dates (purple = effective dates)', ['r_tor_unabs', 'r_on_start_12m', 'r_tor_nhpi'], {})}</div>
  <div class="section panel"><h2>Ontario GST/HST rebate case study: what the data can and cannot show yet</h2><ul class="list">
    <li>Tracked now: Toronto/Ontario new-home prices (NHPI), starts, completions, unsold completed inventory and absorptions, before and after each rebate date, with rates, unemployment and population growth as controls.</li>
    <li>Not yet available: pre-construction and condo sales (BILD/Altus, Urbanation), resale sales (TRREB/CREA) and cancellations. These are licensed and cannot be republished on a public site without permission.</li>
    <li>Ontario's one-year enhanced rebate for all buyers runs 2026-04-01 to 2027-03-31. A surge in agreements before the deadline followed by a drop would be evidence of pulled-forward demand; the countdown above tracks the deadline.</li></ul></div>`;
};
PAGES.policy.after = () => {
  lineChart('polChart', ['r_tor_unabs', 'r_on_start_12m', 'r_tor_nhpi'], {legend: true, policy: true, start: '2018-01-01', y2: ['r_tor_nhpi'], y2title: 'NHPI'});
  document.querySelectorAll('.polpick').forEach(a => a.onclick = ev => { ev.preventDefault(); polSel = a.dataset.p; render(); });
};

// ---- investment property / buy-vs-rent calculator ----
PAGES.invest = () => {
  const F = [['price', 'Purchase price ($)', 800000, 1000], ['down', 'Down payment (%)', 20, 1], ['rate', 'Mortgage rate (%)', 4.5, 0.01], ['amort', 'Amortization (years)', 25, 1], ['rent', 'Monthly rent ($)', 3000, 10], ['tax', 'Property tax ($/yr)', 5000, 100], ['condo', 'Condo fees ($/month)', 600, 10], ['ins', 'Insurance ($/yr)', 1200, 50], ['maint', 'Maintenance (% of price/yr)', 1, 0.1], ['vac', 'Vacancy allowance (%)', 3, 0.5], ['tc', 'Transaction costs (% of price)', 4, 0.5]];
  const a = S('r_tor_ask2')?.stats;
  return `<div class="pagehead"><div><h1>Rental Property Calculator</h1><p>Cash flow, net yield and break-even rent for an investment property, using Canadian semi-annual mortgage compounding. Hypothetical inputs, not advice.</p></div></div>
  <div class="calc"><div class="panel"><form id="invF">${F.map(f => `<label for="i_${f[0]}">${esc(f[1])}<input id="i_${f[0]}" type="number" step="${f[3]}" value="${f[2]}"></label>`).join('')}</form>
  <p class="note">Reference: latest Toronto 2-bedroom asking rent $${fmt(a?.latest, 0)} (${esc(ym(a?.latest_date))}, StatCan experimental).</p></div>
  <div class="panel"><div class="outgrid" id="invOut"></div><p class="note">Net yield (cap rate) = (rent × (1 − vacancy) − operating costs) ÷ price. Cash flow subtracts the mortgage payment. Break-even rent makes monthly cash flow zero. Principal repayment is shown separately because it builds equity rather than being a cost.</p></div></div>`;
};
PAGES.invest.after = () => {
  const run = () => {
    const g = k => +$('#i_' + k).value || 0; const P = g('price'), L = P * (1 - g('down') / 100);
    const pay = pmt(L, g('rate'), g('amort')); const r = Math.pow(1 + g('rate') / 200, 1 / 6) - 1; const int1 = L * r; const prin1 = pay - int1;
    const eff = g('rent') * (1 - g('vac') / 100); const opex = g('tax') / 12 + g('condo') + g('ins') / 12 + P * g('maint') / 100 / 12;
    const noi = eff - opex; const cf = noi - pay; const cap = noi * 12 / P * 100; const cash = P * g('down') / 100 + P * g('tc') / 100;
    const be = (pay + opex) / (1 - g('vac') / 100);
    const out = [['Monthly mortgage payment', '$' + fmt(pay, 0)], ['Operating costs / month', '$' + fmt(opex, 0)], ['Net operating income / month', '$' + fmt(noi, 0)], ['Monthly cash flow', '$' + fmt(cf, 0)], ['Annual cash flow', '$' + fmt(cf * 12, 0)], ['Net rental yield (cap rate)', fmt(cap, 2) + '%'], ['Cash-on-cash return', fmt(cf * 12 / cash * 100, 2) + '%'], ['Break-even rent', '$' + fmt(be, 0)], ['First-month principal repaid', '$' + fmt(prin1, 0)], ['Cash invested (down + costs)', '$' + fmt(cash, 0)]];
    $('#invOut').innerHTML = out.map(([a, b], i) => `<div class="out"><span>${esc(a)}</span><b style="${(i === 3 || i === 4) && cf < 0 ? 'color:' + C.red : (i === 3 || i === 4) ? 'color:' + C.green : ''}">${esc(b)}</b></div>`).join('');
  };
  $('#invF').addEventListener('input', run); run();
};


// ---------------- daily market brief ----------------
const longDate = d => new Date(d + 'T12:00:00').toLocaleDateString('en-CA', {weekday: 'long', year: 'numeric', month: 'long', day: 'numeric'});
const TONE = {risk: ['r-elevated', 'Risk building'], calm: ['r-low', 'Easing'], mixed: ['r-moderate', 'Mixed'], neutral: ['r-neutral', 'For information']};
let BRIEF_INDEX = null;
PAGES.brief = () => `<div class="pagehead"><div><h1>Daily Market Brief</h1><p>An automated summary of where Canadian housing stands, written from the official data on this site each morning after the 6 AM (Toronto) refresh.</p></div>
  <div class="controls" style="margin:0"><label>Edition<select id="briefDate"></select></label><button id="briefCopy" type="button">Copy as text</button></div></div>
  <div id="briefBody"><p class="loading">Loading brief…</p></div>`;
PAGES.brief.after = () => {
  const load = d => Promise.all([
      fetch(`data/briefs/${d}.json`).then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }),
      fetch(`data/briefs/${d}.note.json`).then(r => r.ok ? r.json() : null).catch(() => null)])
    .then(([b, n]) => showBrief(b, n))
    .catch(e => { $('#briefBody').innerHTML = `<div class="panel"><h2>Brief unavailable</h2><p class="note">${esc(e.message)}</p></div>`; });
  const go = ix => {
    BRIEF_INDEX = ix;
    if (!ix.length) { $('#briefBody').innerHTML = '<div class="panel"><p class="na">No brief has been generated yet.</p></div>'; return; }
    $('#briefDate').innerHTML = ix.map(e => `<option value="${esc(e.date)}">${esc(e.date)}${e.ca != null ? ' · index ' + fmt(e.ca, 1) : ''}</option>`).join('');
    $('#briefDate').onchange = e => load(e.target.value);
    load(ix[0].date);
  };
  fetch('data/briefs/index.json').then(r => r.ok ? r.json() : []).then(go).catch(() => go([]));
  $('#briefCopy').onclick = () => { const t = window.__briefText || ''; navigator.clipboard && navigator.clipboard.writeText(t).then(() => { $('#briefCopy').textContent = 'Copied'; setTimeout(() => { const b = $('#briefCopy'); if (b) b.textContent = 'Copy as text'; }, 1500); }); };
};
function showBrief(b, note) {
  const ch = b.changes || {items: []};
  const unit = u => (u && u.length <= 3 ? u : '');
  const rows = ch.items.map(x => `<tr><td>${esc(x.name)}</td><td>${x.kind === 'new' ? '<span class="pill r-low">new</span>' : '<span class="pill r-elevated">revised</span>'}</td><td class="n">${esc(x.period)}</td><td class="n">${fmt(x.value, Math.abs(x.value) >= 1000 ? 0 : 2)}${esc(unit(x.units))}</td><td class="n">${x.prev_value == null ? '—' : fmt(x.prev_value, Math.abs(x.prev_value) >= 1000 ? 0 : 2) + esc(unit(x.units))}</td><td>${esc(x.source)}</td></tr>`).join('');
  $('#briefBody').innerHTML = `
  <article class="brief">
    <div class="panel lede"><div class="dateline">${esc(longDate(b.date))} · data as of ${esc((b.data_generated || '').replace('T', ' '))} UTC</div><p>${esc(b.lede)}</p></div>
    ${note ? `<div class="panel analyst section"><div class="dateline">Analyst note · ${esc(note.author || 'Claude (scheduled review)')} · written ${esc((note.written_at || '').replace('T', ' ').slice(0, 16))} UTC</div>
      <h2>${esc(note.headline)}</h2>${(note.paragraphs || []).map(p => `<p>${esc(p)}</p>`).join('')}
      ${(note.watch || []).length ? `<h3>Watching next</h3><ul class="list">${note.watch.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : ''}
      <p class="note">Written by an AI review of the data on this site and checked against it automatically. Descriptive only, not advice. The rule-based commentary below is generated independently from the same data.</p></div>` : ''}
    <div class="grid kpis section" style="margin-top:14px">${b.key_numbers.map(k => `<div class="card"><div class="t">${esc(k.label)}</div><div class="v">${esc(k.value)}</div><div class="chg"><span>${esc(k.change)}</span></div><div class="foot"><span>${esc(k.period)}</span><span>${k.percentile == null ? '' : 'pctile ' + fmt(k.percentile, 0)}</span></div></div>`).join('')}</div>
    <div class="briefcols section">
      <div class="commentary">${b.sections.map(s => { const t = TONE[s.tone] || TONE.neutral; return `<section class="bsec"><h2>${esc(s.title)} <span class="pill ${t[0]}">${t[1]}</span></h2>${s.paragraphs.map(p => `<p>${esc(p)}</p>`).join('')}</section>`; }).join('')}</div>
      <aside class="side">
        <div class="panel"><h3>On the watch list</h3>${b.watch.length ? `<ul class="list">${b.watch.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : '<p class="na">Nothing near a threshold.</p>'}</div>
        <div class="panel" style="margin-top:14px"><h3>How this is written</h3><p class="note">${esc(b.method)}</p><p class="note">Charts and sources for every number: <a href="#canada">Canada</a> · <a href="#supply">Supply</a> · <a href="#rental">Rental</a> · <a href="#regional">Regional</a> · <a href="#policy">Policy</a> · <a href="#sources">Sources</a>.</p></div>
      </aside>
    </div>
    <div class="panel section scroll"><h3>New data ${esc(ch.basis)}</h3>${ch.items.length ? `<table><thead><tr><th>Series</th><th></th><th>Period</th><th>Value</th><th>Previous</th><th>Source</th></tr></thead><tbody>${rows}</tbody></table>` : '<p class="na">No new observations or revisions.</p>'}</div>
  </article>`;
  window.__briefText = [`North American Housing Monitor: Daily Market Brief, ${longDate(b.date)}`, '', b.lede, '',
    ...(note ? ['ANALYST NOTE', note.headline, ...(note.paragraphs || []), ...((note.watch || []).map(w => '- ' + w)), ''] : []),
    ...b.key_numbers.map(k => `- ${k.label}: ${k.value} (${k.period}${k.change ? ', ' + k.change : ''})`), '',
    ...b.sections.flatMap(s => [s.title.toUpperCase(), ...s.paragraphs, '']),
    ...(b.watch.length ? ['WATCH LIST', ...b.watch.map(w => '- ' + w), ''] : []), b.method,
    'https://npirone23.github.io/north-american-housing-monitor/#brief'].join('\n');
}

// ---------------- router ----------------
function buildNav() {
  const cur = location.hash.slice(1) || 'overview';
  $('#nav').innerHTML = NAV.map(([g, items]) => `<div class="grp">${esc(g)}</div>${items.map(([k, l]) => `<a href="#${k}" class="${k === cur ? 'on' : ''}">${esc(l)}</a>`).join('')}`).join('');
}
function render() {
  const k = (location.hash.slice(1) || 'overview'); const page = PAGES[k] || PAGES.overview;
  buildNav(); $('#nav').classList.remove('open');
  try { $('#main').innerHTML = page(); if (page.after) page.after(); }
  catch (e) { $('#main').innerHTML = `<div class="panel"><h2>This view failed to render</h2><p class="note">${esc(e.message)}</p></div>`; console.error(e); }
  window.scrollTo(0, 0);
}
window.addEventListener('hashchange', render);
$('#navToggle').addEventListener('click', () => $('#nav').classList.toggle('open'));
fetch('data/dashboard.json').then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.json(); }).then(j => {
  D = j;
  $('#topmeta').innerHTML = `Data refreshed ${esc(j.generated.replace('T', ' '))} UTC<br>${j.health.series_ok}/${j.health.series_total} sources OK · <a href="#health">system health</a>`;
  render();
}).catch(e => { $('#main').innerHTML = `<div class="panel"><h2>Data could not be loaded</h2><p class="note">${esc(e.message)}</p></div>`; });
}

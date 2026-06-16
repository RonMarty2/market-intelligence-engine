"""Panel de Inspeccion: visor interno sin dependencias externas.

Lee la misma API publica que usara la WEBAPP (docs/03-arquitectura.md).
Muestra el mapa real del departamento seleccionado usando GeoJSON servido por
MIE y el embudo de depuracion para el municipio elegido.
"""

INSPECTOR_HTML = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MIE · Panel de Inspeccion</title>
<style>
  :root {
    --azul:#2563eb; --verde:#059669; --tinta:#111827; --gris:#64748b;
    --linea:#d7dde8; --fondo:#f4f7fb; --suave:#eef6ff; --error:#b91c1c;
  }
  * { box-sizing: border-box; }
  body {
    margin:0; font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    background:var(--fondo); color:var(--tinta);
  }
  header { background:#111827; color:#fff; padding:14px 24px; }
  header h1 { margin:0; font-size:18px; letter-spacing:0; }
  header p { margin:2px 0 0; font-size:13px; color:#cbd5e1; }
  main { width:min(1120px, 100%); max-width:1120px; min-width:0; margin:22px auto; padding:0 16px; display:grid; grid-template-columns:minmax(0, 1fr); gap:16px; overflow-x:hidden; }
  .card { background:#fff; border:1px solid #e5e7eb; border-radius:8px; padding:16px 18px; box-shadow:0 1px 3px rgb(15 23 42 / .08); }
  .card, .panel, .side, .mapa-wrap { min-width:0; max-width:100%; }
  .card h2 { margin:0 0 12px; font-size:15px; letter-spacing:0; }
  .fila { display:flex; flex-wrap:wrap; gap:12px; align-items:end; }
  label { font-size:12px; color:var(--gris); display:block; margin-bottom:4px; }
  select, input { padding:8px 10px; border:1px solid #cbd5e1; border-radius:6px; font-size:14px; min-width:128px; background:#fff; }
  button { background:var(--azul); color:#fff; border:0; border-radius:6px; padding:10px 16px; font-size:14px; cursor:pointer; }
  button:hover { filter:brightness(1.08); }
  .panel { display:grid; grid-template-columns:minmax(0, 1fr) minmax(280px, 340px); gap:16px; align-items:start; }
  .mapa-wrap { display:grid; grid-template-rows:auto auto auto; gap:10px; }
  .mapa-head { display:flex; justify-content:space-between; gap:12px; align-items:center; flex-wrap:wrap; }
  .mapa-head strong { font-size:14px; }
  .pill { display:inline-block; background:#e0f2fe; color:#075985; border:1px solid #bae6fd; border-radius:999px; padding:2px 9px; font-size:12px; }
  .mapa-box { height:clamp(280px, 38vh, 380px); border:1px solid var(--linea); border-radius:8px; background:#fbfdff; overflow:hidden; position:relative; }
  svg { width:100%; height:100%; display:block; }
  .mun { stroke:#334155; stroke-width:.35; vector-effect:non-scaling-stroke; cursor:pointer; transition:opacity .12s ease, stroke-width .12s ease; }
  .mun:hover { opacity:.86; stroke:#020617; stroke-width:1; }
  .mun.selected { stroke:#f59e0b; stroke-width:1.8; }
  .map-empty { position:absolute; inset:0; display:grid; place-items:center; color:var(--gris); font-size:14px; padding:20px; text-align:center; }
  .leyenda { display:flex; align-items:center; gap:10px; color:var(--gris); font-size:12px; flex-wrap:wrap; }
  .grad { width:160px; height:10px; border-radius:999px; background:linear-gradient(90deg, #dbeafe, #38bdf8, #059669); border:1px solid #cbd5e1; }
  .side { display:grid; gap:12px; }
  .stat { border:1px solid #e5e7eb; border-radius:8px; padding:12px; }
  .stat .label { color:var(--gris); font-size:12px; }
  .stat .value { font-size:24px; font-weight:700; font-variant-numeric:tabular-nums; margin-top:2px; }
  .top-list { display:grid; gap:7px; }
  .top-row { display:grid; grid-template-columns:24px 1fr auto; gap:8px; align-items:center; font-size:13px; }
  .top-row span:last-child { font-variant-numeric:tabular-nums; font-weight:600; }
  .detail { border:1px solid #dbeafe; background:#f8fbff; border-radius:8px; padding:10px 12px; font-size:13px; line-height:1.45; }
  .detail strong { display:block; font-size:14px; margin-bottom:2px; }
  .missing-list { display:grid; gap:6px; font-size:13px; }
  .missing-list div { display:flex; justify-content:space-between; gap:10px; border-bottom:1px solid #eef2f7; padding-bottom:5px; }
  .missing-list span:last-child { font-variant-numeric:tabular-nums; font-weight:600; }
  .embudo { display:grid; gap:8px; }
  .paso { display:grid; grid-template-columns:1fr auto; gap:8px; align-items:center; }
  .paso .nombre { font-size:13px; }
  .paso .conteo { font-variant-numeric:tabular-nums; font-weight:600; }
  .barra { grid-column:1 / -1; height:13px; background:#e2e8f0; border-radius:7px; overflow:hidden; }
  .barra > div { height:100%; background:linear-gradient(90deg, var(--azul), var(--verde)); border-radius:7px; }
  .evidencia { font-size:13px; line-height:1.5; border-left:4px solid var(--verde); background:#ecfdf5; padding:10px 14px; border-radius:0 8px 8px 0; }
  .json-toolbar { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-bottom:10px; flex-wrap:wrap; }
  .json-box { max-width:100%; max-height:420px; overflow:auto; background:#0f172a; color:#dbeafe; border-radius:8px; padding:14px; font-size:12px; line-height:1.5; }
  .json-box code { white-space:pre-wrap; overflow-wrap:anywhere; font-family: ui-monospace, SFMono-Regular, Consolas, "Liberation Mono", monospace; }
  button.secundario { background:#334155; }
  .tam-grid { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:12px; }
  .tam-card { border:1px solid #dbeafe; background:#f8fbff; border-radius:8px; padding:12px; display:grid; gap:7px; }
  .tam-card strong { font-size:14px; text-transform:capitalize; }
  .tam-line { display:flex; justify-content:space-between; gap:10px; font-size:13px; }
  .tam-line span:last-child { font-variant-numeric:tabular-nums; font-weight:700; }
  .sample-grid { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:12px; }
  .questionnaire { display:grid; gap:12px; }
  .q-block { border:1px solid #e5e7eb; border-radius:8px; padding:12px; background:#fbfdff; }
  .q-block h3 { margin:0 0 6px; font-size:14px; }
  .q-block ol { margin:8px 0 0; padding-left:22px; display:grid; gap:8px; }
  .q-block li { font-size:13px; line-height:1.4; }
  .q-meta { color:var(--gris); font-size:12px; margin-top:2px; }
  .analysis-grid { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:12px; margin-bottom:12px; }
  .finding-list { margin:0; padding-left:20px; display:grid; gap:6px; font-size:13px; line-height:1.4; }
  .analysis-card { border:1px solid #e5e7eb; border-radius:8px; padding:12px; background:#fbfdff; font-size:13px; }
  .analysis-card strong { display:block; margin-bottom:6px; }
  .matrix { display:grid; gap:8px; }
  .matrix-row { display:grid; grid-template-columns:28px 1fr auto; gap:10px; align-items:center; border:1px solid #e5e7eb; border-radius:8px; padding:10px 12px; background:#fbfdff; font-size:13px; }
  .matrix-row strong { display:block; }
  .score { font-size:22px; font-weight:800; font-variant-numeric:tabular-nums; color:var(--verde); }
  .seal { display:grid; grid-template-columns:160px 1fr; gap:14px; align-items:center; }
  .seal-score { border-radius:14px; border:1px solid #bbf7d0; background:#ecfdf5; color:#065f46; text-align:center; padding:16px; }
  .seal-score strong { display:block; font-size:42px; line-height:1; }
  .error { color:var(--error); font-size:14px; margin:0; }
  .nota { font-size:12px; color:var(--gris); margin:8px 0 0; }
  @media (max-width: 860px) {
    .panel { grid-template-columns:1fr; }
    .tam-grid { grid-template-columns:1fr; }
    .sample-grid { grid-template-columns:1fr; }
    .analysis-grid { grid-template-columns:1fr; }
    .seal { grid-template-columns:1fr; }
    .mapa-box { height:340px; }
  }
</style>
</head>
<body>
<header>
  <h1>MIE · Panel de Inspeccion</h1>
  <p>Cero cajas negras: cada cifra muestra su paso a paso, su fuente y su geometria cuando existe.</p>
</header>
<main>
  <section class="card">
    <h2>1 · Lugar y filtros</h2>
    <div class="fila">
      <div><label>Departamento</label><select id="dep"></select></div>
      <div><label>Municipio</label><select id="mun"></select></div>
      <div><label>Edad desde</label><input id="edad1" type="number" min="0" max="110" value="5"></div>
      <div><label>Edad hasta</label><input id="edad2" type="number" min="0" max="110" value="45"></div>
      <div><label>Sexo</label><select id="sexo"><option value="">Todos</option><option value="mujer">Mujeres</option><option value="hombre">Hombres</option></select></div>
      <div><label>Area</label><select id="area"><option value="">Todas</option><option value="urbana">Urbana</option><option value="rural">Rural</option></select></div>
      <div><label>Metrica del mapa</label><select id="metricMode"><option value="segment">Segmento filtrado</option><option value="population">Poblacion total</option><option value="density">Densidad poblacional</option></select></div>
      <div><label>Ticket promedio</label><input id="ticket" type="number" min="0" step="0.01" value="80"></div>
      <div><label>Frecuencia anual</label><input id="frequency" type="number" min="0" step="0.1" value="12"></div>
      <div><label>SAM alcanzable %</label><input id="serviceable" type="number" min="0" max="100" step="0.1" value="65"></div>
      <div><label>Captura baja %</label><input id="captureLow" type="number" min="0" max="100" step="0.1" value="2"></div>
      <div><label>Captura media %</label><input id="captureMid" type="number" min="0" max="100" step="0.1" value="5"></div>
      <div><label>Captura alta %</label><input id="captureHigh" type="number" min="0" max="100" step="0.1" value="10"></div>
      <div><label>Moneda</label><input id="currency" value="BOB"></div>
      <div><label>Confianza muestra</label><select id="surveyConfidence"><option value="0.95">95%</option><option value="0.90">90%</option><option value="0.99">99%</option></select></div>
      <div><label>Margen error %</label><input id="surveyError" type="number" min="1" max="30" step="0.1" value="5"></div>
      <div><label>Respuesta esperada %</label><input id="responseRate" type="number" min="1" max="100" step="0.1" value="70"></div>
      <div><label>Objetivo encuesta</label><input id="surveyObjective" value="validar un centro de natacion familiar"></div>
      <div><label>Idea de negocio</label><input id="businessIdea" value="centro de natacion en Tiquipaya"></div>
      <div><label>Pregunta abierta</label><select id="includeOpen"><option value="true">Incluir</option><option value="false">No incluir</option></select></div>
      <div><button id="calcular">Calcular y pintar</button></div>
    </div>
    <p class="nota">El mapa puede pintar el segmento filtrado, la poblacion total o la densidad poblacional; el embudo siempre muestra el municipio elegido.</p>
  </section>

  <p class="error" id="error" hidden></p>

  <section class="panel" id="panel" hidden>
    <section class="card mapa-wrap">
      <div class="mapa-head">
        <strong id="mapTitle">Mapa</strong>
        <span class="pill" id="version"></span>
      </div>
      <div class="mapa-box">
        <svg id="mapSvg" viewBox="0 0 780 430" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Mapa de municipios"></svg>
        <div class="map-empty" id="mapEmpty">Calculando capa geografica...</div>
      </div>
      <div class="leyenda">
        <span>Menor concentracion</span><span class="grad"></span><span>Mayor concentracion</span>
      </div>
    </section>

    <aside class="side">
      <section class="card">
        <h2>2 · Lectura rapida</h2>
        <div class="stat"><div class="label" id="totalDeptoLabel">Total del segmento en el departamento</div><div class="value" id="totalDepto">0</div></div>
        <div class="stat"><div class="label" id="totalMunLabel">Municipio seleccionado</div><div class="value" id="totalMun">0</div><div class="nota" id="munLabel"></div></div>
        <div class="detail" id="mapDetail">Selecciona o pasa el cursor por un municipio.</div>
      </section>
      <section class="card">
        <h2>3 · Municipios con mayor peso</h2>
        <div class="top-list" id="ranking"></div>
      </section>
      <section class="card">
        <h2>4 · Sin geometria disponible</h2>
        <div class="missing-list" id="missingShapes"></div>
      </section>
    </aside>
  </section>

  <section class="card" id="resultado" hidden>
    <h2>5 · Depuracion paso a paso</h2>
    <div class="embudo" id="embudo"></div>
  </section>

  <section class="card" id="marketSizing" hidden>
    <h2>6 · TAM/SAM/SOM</h2>
    <p class="nota" id="marketSizingNote"></p>
    <div class="tam-grid" id="marketCards"></div>
  </section>

  <section class="card" id="surveySample" hidden>
    <h2>7 · Tamaño de muestra</h2>
    <p class="nota" id="surveyNote"></p>
    <div class="sample-grid">
      <div class="stat"><div class="label">Respuestas completas requeridas</div><div class="value" id="sampleCompleted">0</div></div>
      <div class="stat"><div class="label">Invitaciones sugeridas</div><div class="value" id="sampleInvitations">0</div></div>
      <div class="stat"><div class="label">Poblacion objetivo</div><div class="value" id="samplePopulation">0</div></div>
    </div>
  </section>

  <section class="card" id="surveyQuestionnaire" hidden>
    <h2>8 · Cuestionario base</h2>
    <p class="nota" id="questionnaireNote"></p>
    <div class="questionnaire" id="questionnaireBlocks"></div>
  </section>

  <section class="card" id="surveyAnalysis" hidden>
    <h2>9 · Análisis de respuestas demo</h2>
    <p class="nota" id="analysisNote"></p>
    <div class="analysis-grid">
      <div class="stat"><div class="label">Respuestas importadas</div><div class="value" id="analysisResponses">0</div></div>
      <div class="stat"><div class="label">Completitud</div><div class="value" id="analysisCompleteness">0%</div></div>
      <div class="stat"><div class="label">Interés promedio</div><div class="value" id="analysisInterest">0</div></div>
    </div>
    <div class="analysis-card">
      <strong>Hallazgos base</strong>
      <ul class="finding-list" id="analysisFindings"></ul>
    </div>
  </section>

  <section class="card" id="competitionMatrix" hidden>
    <h2>10 · Competencia</h2>
    <p class="nota" id="competitionNote"></p>
    <div class="matrix" id="competitionRows"></div>
  </section>

  <section class="card" id="digitalSignals" hidden>
    <h2>11 · Señales digitales demo</h2>
    <p class="nota" id="signalsNote"></p>
    <div class="analysis-grid">
      <div class="stat"><div class="label">Interés digital</div><div class="value" id="signalsScore">0</div></div>
      <div class="stat"><div class="label">Señales confiables</div><div class="value" id="signalsReliable">0</div></div>
      <div class="stat"><div class="label">Señales totales</div><div class="value" id="signalsCount">0</div></div>
    </div>
    <div class="analysis-card">
      <strong>Lectura inicial</strong>
      <ul class="finding-list" id="signalsFindings"></ul>
    </div>
  </section>

  <section class="card" id="simulationPanel" hidden>
    <h2>12 · Simulación Monte Carlo</h2>
    <p class="nota" id="simulationNote"></p>
    <div class="analysis-grid">
      <div class="stat"><div class="label">Ingresos pesimistas</div><div class="value" id="simLow">0</div></div>
      <div class="stat"><div class="label">Ingresos esperados</div><div class="value" id="simMid">0</div></div>
      <div class="stat"><div class="label">Ingresos optimistas</div><div class="value" id="simHigh">0</div></div>
    </div>
    <div class="analysis-card">
      <strong>Clientes capturados estimados</strong>
      <ul class="finding-list" id="simulationFindings"></ul>
    </div>
  </section>

  <section class="card" id="qualitySeal" hidden>
    <h2>13 · Sello de calidad</h2>
    <div class="seal">
      <div class="seal-score"><strong id="qualityScore">0</strong><span id="qualityLabel">sin calcular</span></div>
      <div>
        <p class="nota" id="qualityVerdict"></p>
        <ul class="finding-list" id="qualityRecommendations"></ul>
      </div>
    </div>
  </section>

  <section class="card" id="academicReport" hidden>
    <h2>14 · Salida académica básica</h2>
    <p class="nota" id="reportNote"></p>
    <div class="analysis-card">
      <strong>Secciones generadas</strong>
      <ul class="finding-list" id="reportSections"></ul>
    </div>
  </section>

  <section class="card" id="fuentes" hidden>
    <h2>15 · Evidencia</h2>
    <div id="tarjetas"></div>
  </section>
  <section class="card" id="webappPackage" hidden>
    <h2>16 · JSON para WEBAPP</h2>
    <div class="json-toolbar">
      <span class="nota" id="snapshotSummary">Paquete visual listo para consumir.</span>
      <button class="secundario" id="copySnapshot" type="button">Copiar JSON</button>
    </div>
    <pre class="json-box"><code id="snapshotJson">{}</code></pre>
  </section>
</main>
<script>
const $ = id => document.getElementById(id);
const fmt = n => Number(n || 0).toLocaleString('es-BO');
const fmtDecimal = n => Number(n || 0).toLocaleString('es-BO', {maximumFractionDigits:2});
const W = 780, H = 430, PAD = 64;
let GEO = [];
let selectedCode = null;
let latestSnapshotText = '';

async function api(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || data.error?.message || 'Error en la consulta');
  return data;
}

async function cargarGeo() {
  const data = await api('/v1/geo');
  GEO = data.result.departments;
  $('dep').innerHTML = GEO.map(d => `<option value="BO-${d.codigo}">${d.nombre}</option>`).join('');
  const cbba = GEO.findIndex(d => d.nombre === 'Cochabamba');
  if (cbba >= 0) $('dep').value = `BO-${GEO[cbba].codigo}`;
  cargarMunicipios();
}

function cargarMunicipios() {
  const dep = GEO.find(d => `BO-${d.codigo}` === $('dep').value);
  const municipios = dep.provincias.flatMap(p =>
    p.municipios.map(m => ({
      code: `BO-${dep.codigo}-${p.codigo}-${m.codigo}`,
      name: m.nombre
    }))
  ).sort((a, b) => a.name.localeCompare(b.name, 'es'));
  $('mun').innerHTML = municipios.map(m => `<option value="${m.code}">${m.name}</option>`).join('');
  const tiquipaya = municipios.find(m => m.name === 'Tiquipaya');
  if (tiquipaya) $('mun').value = tiquipaya.code;
}

function filtros() {
  const result = [];
  const edadDesde = Number($('edad1').value);
  const edadHasta = Number($('edad2').value);
  if (edadDesde || edadHasta) result.push({variable:'edad', between:[edadDesde, edadHasta]});
  if ($('sexo').value) result.push({variable:'sexo', equals:$('sexo').value});
  if ($('area').value) result.push({variable:'area', equals:$('area').value});
  return result;
}

function color(intensity) {
  const t = Math.max(0, Math.min(1, Number(intensity || 0)));
  const start = [219, 234, 254], mid = [56, 189, 248], end = [5, 150, 105];
  const a = t < .55 ? start : mid;
  const b = t < .55 ? mid : end;
  const local = t < .55 ? t / .55 : (t - .55) / .45;
  const rgb = a.map((v, i) => Math.round(v + (b[i] - v) * local));
  return `rgb(${rgb[0]}, ${rgb[1]}, ${rgb[2]})`;
}

function isDensityLayer(layer) {
  return layer?.metric?.includes('density');
}

function valueText(item, layer) {
  if (!item) return '0';
  if (isDensityLayer(layer)) return `${fmtDecimal(item.density_per_km2 || item.value)} hab/km2`;
  return fmt(item.value);
}

function eachPoint(coords, visit) {
  if (typeof coords[0] === 'number') {
    visit(coords[0], coords[1]);
    return;
  }
  coords.forEach(part => eachPoint(part, visit));
}

function pathForGeometry(geometry, project) {
  return geometry.coordinates.map(polygon =>
    polygon.map(ring => ring.map((point, index) => {
      const [x, y] = project(point[0], point[1]);
      return `${index ? 'L' : 'M'}${x.toFixed(2)} ${y.toFixed(2)}`;
    }).join(' ') + ' Z').join(' ')
  ).join(' ');
}

async function cargarShapes(items) {
  const settled = await Promise.allSettled(items.map(async item => {
    const data = await api(item.shape_url);
    return [item.code, data.result.shape];
  }));
  const shapes = new Map();
  for (const result of settled) {
    if (result.status === 'fulfilled') shapes.set(result.value[0], result.value[1]);
  }
  return shapes;
}

function renderRanking(items, layer) {
  $('ranking').innerHTML = items.slice(0, 7).map(item => `
    <div class="top-row">
      <span>${item.rank}</span>
      <span>${item.municipality}</span>
      <span>${valueText(item, layer)}</span>
    </div>`).join('');
}

function mostrarDetalle(item, label = 'Municipio', layer = null) {
  if (!item) {
    $('mapDetail').textContent = 'Selecciona o pasa el cursor por un municipio.';
    return;
  }
  if (isDensityLayer(layer)) {
    const density = item.area_km2 ? valueText(item, layer) : 'No calculable sin geometria';
    $('mapDetail').innerHTML = `
      <strong>${label}: ${item.municipality}</strong>
      ${item.province}, ${item.department}<br>
      Densidad: ${density}<br>
      Poblacion: ${fmt(item.population)}<br>
      Area aprox.: ${item.area_km2 ? fmtDecimal(item.area_km2) + ' km2' : 'sin geometria'}`;
    return;
  }
  $('mapDetail').innerHTML = `
    <strong>${label}: ${item.municipality}</strong>
    ${item.province}, ${item.department}<br>
    Valor: ${fmt(item.value)}<br>
    Peso departamental: ${(100 * item.share).toFixed(2)}%`;
}

function renderMissing(items, shapes) {
  const missing = items.filter(item => !shapes.has(item.code));
  if (!missing.length) {
    $('missingShapes').innerHTML = '<div><span>Cobertura completa</span><span>OK</span></div>';
    return;
  }
  $('missingShapes').innerHTML = missing.map(item => `
    <div><span>${item.municipality}</span><span>${fmt(item.population || item.value)}</span></div>
  `).join('');
}

function renderMap(layer, shapes) {
  const itemsByCode = new Map(layer.items.map(item => [item.code, item]));
  const features = [...shapes.values()];
  const svg = $('mapSvg');
  svg.innerHTML = '';
  if (!features.length) {
    $('mapEmpty').textContent = 'No hay geometria disponible para este departamento.';
    $('mapEmpty').hidden = false;
    return;
  }

  let minLon = Infinity, maxLon = -Infinity, minLat = Infinity, maxLat = -Infinity;
  features.forEach(feature => eachPoint(feature.geometry.coordinates, (lon, lat) => {
    minLon = Math.min(minLon, lon); maxLon = Math.max(maxLon, lon);
    minLat = Math.min(minLat, lat); maxLat = Math.max(maxLat, lat);
  }));
  const scale = Math.min((W - PAD * 2) / (maxLon - minLon), (H - PAD * 2) / (maxLat - minLat));
  const usedW = (maxLon - minLon) * scale;
  const usedH = (maxLat - minLat) * scale;
  const offsetX = (W - usedW) / 2;
  const offsetY = (H - usedH) / 2;
  const project = (lon, lat) => [offsetX + (lon - minLon) * scale, offsetY + (maxLat - lat) * scale];

  features.forEach(feature => {
    const item = itemsByCode.get(feature.properties.code);
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', pathForGeometry(feature.geometry, project));
    path.setAttribute('fill', color(item?.intensity || 0));
    path.setAttribute('fill-rule', 'evenodd');
    path.setAttribute('class', `mun${feature.properties.code === selectedCode ? ' selected' : ''}`);
    path.dataset.code = feature.properties.code;
    path.innerHTML = `<title>${feature.properties.municipality || feature.properties.department}: ${valueText(item, layer)}</title>`;
    path.addEventListener('mouseenter', () => mostrarDetalle(item, 'Vista', layer));
    path.addEventListener('mouseleave', () => mostrarDetalle(itemsByCode.get(selectedCode), 'Seleccionado', layer));
    path.addEventListener('click', () => {
      const code = feature.properties.code;
      if (code) {
        $('mun').value = code;
        calcular();
      }
    });
    svg.appendChild(path);
  });
  $('mapEmpty').hidden = true;
}

function pctInput(id) {
  return Number($(id).value || 0) / 100;
}

function money(value, currency) {
  return `${Number(value || 0).toLocaleString('es-BO', {maximumFractionDigits:2})} ${currency}`;
}

function tamBody(filterList) {
  return {
    geo: { code: $('mun').value },
    filters: filterList,
    currency: $('currency').value || 'BOB',
    assumptions: {
      average_ticket: Number($('ticket').value || 0),
      purchase_frequency_per_year: Number($('frequency').value || 0),
      serviceable_share: pctInput('serviceable')
    },
    scenarios: [
      {name: 'conservador', capture_rate: pctInput('captureLow')},
      {name: 'esperado', capture_rate: pctInput('captureMid')},
      {name: 'optimista', capture_rate: pctInput('captureHigh')}
    ]
  };
}

function renderMarketSizing(tamData) {
  const result = tamData.result;
  $('marketSizingNote').textContent = `Segmento: ${fmt(result.segment_size)} personas · moneda: ${result.currency}`;
  $('marketCards').innerHTML = result.scenarios.map(scenario => `
    <div class="tam-card">
      <strong>${scenario.name}</strong>
      <div class="tam-line"><span>TAM anual</span><span>${money(scenario.tam.annual_value, result.currency)}</span></div>
      <div class="tam-line"><span>SAM anual</span><span>${money(scenario.sam.annual_value, result.currency)}</span></div>
      <div class="tam-line"><span>SOM anual</span><span>${money(scenario.som.annual_value, result.currency)}</span></div>
      <div class="nota">Captura: ${(scenario.assumptions.capture_rate * 100).toFixed(1)}% · Gasto anual/cliente: ${money(scenario.assumptions.annual_spend_per_customer, result.currency)}</div>
    </div>
  `).join('');
  $('marketSizing').hidden = false;
}

function sampleBody(filterList) {
  return {
    geo: { code: $('mun').value },
    filters: filterList,
    confidence_level: Number($('surveyConfidence').value || 0.95),
    margin_error: pctInput('surveyError'),
    expected_proportion: 0.5,
    expected_response_rate: pctInput('responseRate')
  };
}

function questionnaireBody(filterList) {
  return {
    ...sampleBody(filterList),
    objective: $('surveyObjective').value || 'validar idea de mercado',
    business_idea: $('businessIdea').value || null,
    include_open_questions: $('includeOpen').value === 'true'
  };
}

function renderSurveySample(sampleData) {
  const result = sampleData.result;
  $('surveyNote').textContent = `Confianza ${(result.parameters.confidence_level * 100).toFixed(0)}% · margen ±${(result.parameters.margin_error * 100).toFixed(1)}% · respuesta esperada ${(result.parameters.expected_response_rate * 100).toFixed(1)}%`;
  $('sampleCompleted').textContent = fmt(result.sample.completed_responses_required);
  $('sampleInvitations').textContent = fmt(result.sample.invitations_required);
  $('samplePopulation').textContent = fmt(result.target_population);
  $('surveySample').hidden = false;
}

function renderQuestionnaire(questionnaireData) {
  const result = questionnaireData.result;
  $('questionnaireNote').textContent = `${result.question_count} preguntas · ${result.blocks.length} bloques · muestra ${fmt(result.sample.completed_responses_required)} respuestas`;
  $('questionnaireBlocks').innerHTML = result.blocks.map(block => `
    <div class="q-block">
      <h3>${block.title}</h3>
      <div class="q-meta">${block.purpose}</div>
      <ol>
        ${block.questions.map(question => `
          <li>
            ${question.text}
            <div class="q-meta">${question.type} · ${question.maps_to}${question.options ? ' · opciones: ' + question.options.join(', ') : ''}</div>
          </li>
        `).join('')}
      </ol>
    </div>
  `).join('');
  $('surveyQuestionnaire').hidden = false;
}

function questionnaireDefinitions(questionnaireData) {
  return questionnaireData.result.blocks.flatMap(block =>
    block.questions.map(question => ({
      id: question.id,
      text: question.text,
      type: question.type,
      maps_to: question.maps_to,
      options: question.options || []
    }))
  );
}

function surveyImportBody(questionnaireData) {
  return {
    survey_id: 'panel-demo-natacion-tiquipaya',
    source: 'panel_demo_csv',
    questions: questionnaireDefinitions(questionnaireData),
    csv_text: [
      'Nombre,Correo,screen_age,interest_level,willingness_to_pay,preferred_channel,open_improvement',
      'Ana,ana@example.com,30,5,101 a 200,"WhatsApp; Redes sociales",Horarios flexibles',
      'Beto,beto@example.com,42,4,50 a 100,Redes sociales,"Que sea seguro y limpio"',
      'Ceci,ceci@example.com,25,5,101 a 200,WhatsApp,Profesores buenos'
    ].join('\\n')
  };
}

function renderSurveyAnalysis(importData, analysisData) {
  const result = analysisData.result;
  const interest = result.questions.find(question => question.id === 'interest_level');
  $('analysisNote').textContent = `Demo: ${importData.result.rows_imported} respuestas importadas desde CSV; columnas personales removidas: ${importData.result.quality.pii_columns_removed.join(', ') || 'ninguna'}.`;
  $('analysisResponses').textContent = fmt(result.response_count);
  $('analysisCompleteness').textContent = `${(result.completeness.answer_rate * 100).toFixed(0)}%`;
  $('analysisInterest').textContent = interest?.summary ? interest.summary.average.toFixed(1) : 'n/d';
  $('analysisFindings').innerHTML = result.key_findings.map(finding => `<li>${finding}</li>`).join('');
  $('surveyAnalysis').hidden = false;
}

function competitionBody(snapshotData) {
  const ticket = Number($('ticket').value || 80);
  return {
    category: $('businessIdea').value || $('surveyObjective').value || 'idea de negocio',
    geo: { code: $('mun').value },
    target_segment: `${fmt(snapshotData.result.headline.segment_size)} personas filtradas en ${snapshotData.result.geo.label}`,
    target_channels: ['WhatsApp', 'Redes sociales', 'Google'],
    own_offer: {
      name: $('businessIdea').value || 'Oferta propia',
      location: snapshotData.result.geo.municipality || snapshotData.result.geo.label,
      offer: $('surveyObjective').value || 'propuesta del estudio',
      price_min: ticket,
      price_max: ticket * 1.5,
      channels: ['WhatsApp', 'Redes sociales'],
      strengths: ['enfoque familiar', 'cercania geografica'],
      weaknesses: ['marca nueva'],
      source: 'supuesto editable de la WEBAPP'
    },
    competitors: [
      {
        name: 'Competidor A',
        location: 'Quillacollo',
        offer: 'clases y piscina recreativa',
        price_min: ticket * 0.8,
        price_max: ticket * 1.2,
        channels: ['Facebook', 'WhatsApp'],
        strengths: ['precio bajo', 'experiencia'],
        weaknesses: ['distancia para Tiquipaya'],
        rating: 4.2,
        review_count: 50,
        source: 'ficha manual editable'
      },
      {
        name: 'Competidor B',
        location: 'Cochabamba',
        offer: 'club con infraestructura amplia',
        price_min: ticket * 1.8,
        price_max: ticket * 2.6,
        channels: ['Google'],
        strengths: ['infraestructura', 'marca conocida'],
        weaknesses: ['precio alto'],
        rating: 4.6,
        review_count: 80,
        source: 'ficha manual editable'
      },
      {
        name: 'Competidor C',
        location: 'Sacaba',
        offer: 'escuela deportiva',
        channels: ['Redes sociales'],
        strengths: ['profesores conocidos'],
        weaknesses: ['sin precio publicado'],
        source: null
      }
    ]
  };
}

function renderCompetition(competitionData) {
  const result = competitionData.result;
  $('competitionNote').textContent = `${result.competitor_count} competidores comparados · mejor puntaje competidor ${result.benchmarks.best_competitor_score ?? 'n/d'} · oferta propia ${result.benchmarks.own_offer_score ?? 'n/d'}`;
  $('competitionRows').innerHTML = result.matrix.map(row => `
    <div class="matrix-row">
      <span>${row.rank}</span>
      <div>
        <strong>${row.name}</strong>
        <div class="q-meta">Precio ${row.criteria.price}/100 · acceso ${row.criteria.access}/100 · confianza ${row.criteria.trust}/100 · evidencia ${row.evidence_level}</div>
      </div>
      <span class="score">${row.weighted_score}</span>
    </div>
  `).join('');
  $('competitionMatrix').hidden = false;
}

function signalsBody(snapshotData) {
  return {
    topic: $('businessIdea').value || $('surveyObjective').value || 'idea de negocio',
    geo: { code: $('mun').value },
    signals: [
      {
        source_name: 'Google Trends',
        source_type: 'trends',
        metric: 'search_interest_index',
        value: 72,
        baseline: 50,
        method: 'consulta manual/export oficial cargado por WEBAPP',
        reliability: 80,
        url: 'https://trends.google.com/',
        geo_label: snapshotData.result.scope.department
      },
      {
        source_name: 'Google Maps',
        source_type: 'maps',
        metric: 'nearby_competitor_count',
        value: 6,
        baseline: 3,
        method: 'conteo manual de resultados visibles',
        reliability: 70,
        url: 'https://maps.google.com/',
        geo_label: snapshotData.result.geo.municipality || snapshotData.result.geo.label
      },
      {
        source_name: 'Red social publica',
        source_type: 'social',
        metric: 'monthly_mentions',
        value: 35,
        baseline: 20,
        method: 'conteo manual permitido por la plataforma',
        reliability: 45,
        notes: 'Demo: reemplazar por fuente estable o API oficial si existe.'
      }
    ]
  };
}

function renderDigitalSignals(signalsData) {
  const result = signalsData.result;
  $('signalsNote').textContent = `${result.digital_interest_label} · ${result.signal_count} señales · no se hace scraping desde MIE`;
  $('signalsScore').textContent = result.digital_interest_score;
  $('signalsReliable').textContent = fmt(result.reliable_signal_count);
  $('signalsCount').textContent = fmt(result.signal_count);
  $('signalsFindings').innerHTML = [...result.opportunities, ...result.risks].slice(0, 5).map(item => `<li>${item}</li>`).join('');
  $('digitalSignals').hidden = false;
}

function simulationBody(snapshotData, tamData) {
  const expected = tamData.result.scenarios.find(scenario => scenario.name === 'esperado') || tamData.result.scenarios[1] || tamData.result.scenarios[0];
  const annualSpend = expected.assumptions.annual_spend_per_customer;
  const serviceable = expected.assumptions.serviceable_share;
  const capture = expected.assumptions.capture_rate;
  return {
    study_id: 'panel-demo-natacion-tiquipaya',
    kind: 'market',
    currency: tamData.result.currency,
    n_runs: 10000,
    seed: 123,
    target_population: {
      low: Math.max(1, Math.round(snapshotData.result.headline.segment_size * 0.85)),
      expected: snapshotData.result.headline.segment_size,
      high: Math.round(snapshotData.result.headline.segment_size * 1.15)
    },
    annual_spend_per_customer: {
      low: Math.max(1, Math.round(annualSpend * 0.75)),
      expected: annualSpend,
      high: Math.round(annualSpend * 1.35)
    },
    serviceable_share: {
      low: Math.max(0.01, serviceable * 0.7),
      expected: serviceable,
      high: Math.min(1, serviceable * 1.15)
    },
    capture_rate: {
      low: Math.max(0.001, capture * 0.5),
      expected: capture,
      high: Math.min(1, capture * 1.8)
    }
  };
}

async function runSimulation(snapshotData, tamData) {
  const created = await api('/v1/simulation', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(simulationBody(snapshotData, tamData))});
  const job = await api(created.result.status_url);
  return { created, job };
}

function renderSimulation(simulationData) {
  const result = simulationData.job.result.result;
  $('simulationNote').textContent = `${result.n_runs.toLocaleString('es-BO')} corridas · seed ${result.seed} · moneda ${result.currency}`;
  $('simLow').textContent = `${fmt(result.scenarios.pesimista.annual_revenue)} ${result.currency}`;
  $('simMid').textContent = `${fmt(result.scenarios.esperado.annual_revenue)} ${result.currency}`;
  $('simHigh').textContent = `${fmt(result.scenarios.optimista.annual_revenue)} ${result.currency}`;
  $('simulationFindings').innerHTML = [
    `Pesimista: ${fmt(result.scenarios.pesimista.captured_customers)} clientes capturados.`,
    `Esperado: ${fmt(result.scenarios.esperado.captured_customers)} clientes capturados.`,
    `Optimista: ${fmt(result.scenarios.optimista.captured_customers)} clientes capturados.`
  ].map(item => `<li>${item}</li>`).join('');
  $('simulationPanel').hidden = false;
}

function validationBody(snapshotData, tamData, sampleData, importData, analysisData, competitionData, signalsData, simulationData) {
  const simulationResult = simulationData.job.result.result;
  return {
    hypothesis: `${$('businessIdea').value || 'La propuesta'} tiene demanda viable en ${snapshotData.result.geo.label}`,
    evidence: [
      {title: 'Segmento censal', source_type: 'census', confidence_score: snapshotData.evidence[0]?.confianza || 95, supports: snapshotData.result.headline.segment_size > 0, weight: 1.2},
      {title: 'TAM/SAM/SOM', source_type: 'market_sizing', confidence_score: tamData.evidence[1]?.confianza || 55, supports: tamData.result.segment_size > 0, weight: 1},
      {title: 'Muestra de encuesta', source_type: 'survey_method', confidence_score: sampleData.evidence[1]?.confianza || 85, supports: sampleData.result.sample.completed_responses_required > 0, weight: .9},
      {title: 'Respuestas de encuesta demo', source_type: 'survey', confidence_score: analysisData.evidence[1]?.confianza || 70, supports: analysisData.result.response_count > 0, weight: 1},
      {title: 'Matriz competitiva', source_type: 'competitor', confidence_score: competitionData.evidence[0]?.confianza || 65, supports: competitionData.result.competitor_count >= 3, weight: .8},
      {title: 'Señales digitales', source_type: 'signals', confidence_score: signalsData.evidence[0]?.confianza || 60, supports: signalsData.result.digital_interest_score >= 55, weight: .7},
      {title: 'Simulación Monte Carlo', source_type: 'simulation', confidence_score: simulationData.job.evidence[0]?.confianza || 70, supports: simulationResult.scenarios.esperado.annual_revenue > 0, weight: .8}
    ],
    methodology_checks: {
      has_census_segment: snapshotData.result.headline.segment_size > 0,
      has_market_sizing: Boolean(tamData.result.market_type),
      has_survey_sample: sampleData.result.sample.completed_responses_required > 0,
      has_survey_analysis: analysisData.result.response_count > 0,
      has_competition_matrix: competitionData.result.competitor_count >= 3,
      has_simulation: simulationResult.n_runs >= 10000,
      has_traceability: true,
      no_personal_data: true
    },
    minimum_quality_score: 70
  };
}

function renderQualitySeal(validationData) {
  const result = validationData.result;
  $('qualityScore').textContent = result.score;
  $('qualityLabel').textContent = `${result.score_label} · ${result.passes_minimum ? 'aprobado' : 'requiere trabajo'}`;
  $('qualityVerdict').textContent = `${result.verdict} · evidencia ${result.components.evidence_confidence}/100 · metodologia ${result.components.methodology_completeness}/100`;
  $('qualityRecommendations').innerHTML = result.recommendations.map(recommendation => `<li>${recommendation}</li>`).join('');
  $('qualitySeal').hidden = false;
}

function currentPackage(snapshotData, tamData, sampleData, questionnaireData, importData, analysisData, competitionData, signalsData, simulationData, validationData, reportData = null) {
  const payload = {
    visual_snapshot: snapshotData,
    tam_sam_som: tamData,
    survey_sample_size: sampleData,
    survey_questionnaire: questionnaireData,
    survey_response_import: importData,
    survey_response_analysis: analysisData,
    competition_matrix: competitionData,
    digital_signals: signalsData,
    simulation: simulationData,
    quality_seal: validationData
  };
  if (reportData) payload.academic_report = reportData;
  return payload;
}

async function runReport(snapshotData, tamData, sampleData, questionnaireData, importData, analysisData, competitionData, signalsData, simulationData, validationData) {
  const packagePayload = currentPackage(snapshotData, tamData, sampleData, questionnaireData, importData, analysisData, competitionData, signalsData, simulationData, validationData);
  const created = await api('/v1/report', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({
    study_id: 'panel-demo-natacion-tiquipaya',
    title: $('businessIdea').value || $('surveyObjective').value || 'Estudio de mercado',
    hypothesis: `${$('businessIdea').value || 'La propuesta'} tiene demanda viable en ${snapshotData.result.geo.label}`,
    package: packagePayload
  })});
  const job = await api(created.result.status_url);
  return { created, job };
}

function renderAcademicReport(reportData) {
  const result = reportData.job.result.result;
  $('reportNote').textContent = `${result.section_count} secciones · ${result.references.length} fuentes · formato ${result.format}`;
  $('reportSections').innerHTML = result.sections.slice(0, 8).map(section => `<li>${section.title}</li>`).join('');
  $('academicReport').hidden = false;
}

function renderCombinedSnapshot(snapshotData, tamData, sampleData, questionnaireData, importData, analysisData, competitionData, signalsData, simulationData, validationData, reportData) {
  latestSnapshotText = JSON.stringify(currentPackage(snapshotData, tamData, sampleData, questionnaireData, importData, analysisData, competitionData, signalsData, simulationData, validationData, reportData), null, 2);
  $('snapshotJson').textContent = latestSnapshotText;
  $('snapshotSummary').textContent = `${snapshotData.result.package_type} + ${tamData.result.market_type} + ${questionnaireData.result.survey_type} + ${analysisData.result.survey_type} + ${competitionData.result.market_type} + ${signalsData.result.signal_type} + ${simulationData.job.result.result.simulation_type} + ${validationData.result.validation_type} + ${reportData.job.result.result.report_type} · ${snapshotData.result.geo.label}`;
  $('copySnapshot').textContent = 'Copiar JSON';
  $('webappPackage').hidden = false;
}

function renderSnapshot(snapshotData) {
  latestSnapshotText = JSON.stringify(snapshotData, null, 2);
  $('snapshotJson').textContent = latestSnapshotText;
  $('snapshotSummary').textContent = `${snapshotData.result.package_type} · ${snapshotData.result.geo.label} · request ${snapshotData.meta.request_id}`;
  $('copySnapshot').textContent = 'Copiar JSON';
  $('webappPackage').hidden = false;
}

async function calcular() {
  $('error').hidden = true;
  $('panel').hidden = false;
  $('mapEmpty').hidden = false;
  $('mapEmpty').textContent = 'Calculando capa geografica...';
  try {
    const dep = GEO.find(d => `BO-${d.codigo}` === $('dep').value);
    const filterList = filtros();
    const segmentBody = {
      geo: { code: $('mun').value },
      filters: filterList
    };
    const metricMode = $('metricMode').value;
    const mapFilters = metricMode === 'segment' ? filterList : [];
    const mapEndpoint = metricMode === 'density' ? '/v1/visuals/population-density-map' : '/v1/visuals/population-map';
    const mapBody = {
      geo: { department: dep.nombre },
      filters: mapFilters
    };
    const snapshotBody = {
      geo: { code: $('mun').value },
      filters: filterList,
      top_n: 7
    };
    const [segmentData, mapData, snapshotData, tamData, sampleData, questionnaireData] = await Promise.all([
      api('/v1/segment', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(segmentBody)}),
      api(mapEndpoint, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(mapBody)}),
      api('/v1/visuals/market-snapshot', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(snapshotBody)}),
      api('/v1/tam-sam-som', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(tamBody(filterList))}),
      api('/v1/survey/sample-size', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(sampleBody(filterList))}),
      api('/v1/survey/generate', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(questionnaireBody(filterList))})
    ]);

    const layer = mapData.result;
    const selected = layer.items.find(item => item.code === $('mun').value);
    selectedCode = selected?.code || null;
    const isSegmentMap = layer.metric === 'segment_size';
    const isDensityMap = isDensityLayer(layer);
    const metricLabel = isDensityMap ? 'densidad poblacional' : (isSegmentMap ? 'segmento filtrado' : 'poblacion total');
    $('mapTitle').textContent = `${dep.nombre}: ${metricLabel} por municipio`;
    $('version').textContent = mapData.meta.dataset_version;
    $('totalDeptoLabel').textContent = isSegmentMap ? 'Total del segmento en el departamento' : 'Poblacion total del departamento';
    $('totalMunLabel').textContent = isDensityMap ? 'Densidad del municipio seleccionado' : (isSegmentMap ? 'Segmento en municipio seleccionado' : 'Poblacion del municipio seleccionado');
    $('totalDepto').textContent = fmt(layer.total);
    $('totalMun').textContent = valueText(selected, layer);
    $('munLabel').textContent = selected?.label || $('mun').selectedOptions[0]?.textContent || $('mun').value;
    renderRanking(layer.items, layer);
    const shapes = await cargarShapes(layer.items);
    renderMissing(layer.items, shapes);
    mostrarDetalle(selected, 'Seleccionado', layer);
    renderMap(layer, shapes);

    const base = segmentData.result.base_population || 1;
    $('embudo').innerHTML = segmentData.result.funnel.map(step => `
      <div class="paso">
        <span class="nombre">${step.accion}</span>
        <span class="conteo">${fmt(step.conteo)}</span>
        <div class="barra"><div style="width:${Math.max(100 * step.conteo / base, 0.5)}%"></div></div>
      </div>`).join('');
    renderMarketSizing(tamData);
    renderSurveySample(sampleData);
    renderQuestionnaire(questionnaireData);
    const surveyImportData = await api('/v1/survey/import', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(surveyImportBody(questionnaireData))});
    const surveyAnalysisData = await api('/v1/survey/analyze', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({response_set: surveyImportData})});
    renderSurveyAnalysis(surveyImportData, surveyAnalysisData);
    const competitionData = await api('/v1/competition', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(competitionBody(snapshotData))});
    renderCompetition(competitionData);
    const signalsData = await api('/v1/signals', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(signalsBody(snapshotData))});
    renderDigitalSignals(signalsData);
    const simulationData = await runSimulation(snapshotData, tamData);
    renderSimulation(simulationData);
    const validationData = await api('/v1/validation', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(validationBody(snapshotData, tamData, sampleData, surveyImportData, surveyAnalysisData, competitionData, signalsData, simulationData))});
    renderQualitySeal(validationData);
    const reportData = await runReport(snapshotData, tamData, sampleData, questionnaireData, surveyImportData, surveyAnalysisData, competitionData, signalsData, simulationData, validationData);
    renderAcademicReport(reportData);
    $('tarjetas').innerHTML = [...segmentData.evidence, ...mapData.evidence, ...tamData.evidence, ...sampleData.evidence, ...questionnaireData.evidence, ...surveyImportData.evidence, ...surveyAnalysisData.evidence, ...competitionData.evidence, ...signalsData.evidence, ...simulationData.job.evidence, ...validationData.evidence, ...reportData.job.evidence].map(ev => `
      <div class="evidencia">
        <strong>Fuente:</strong> ${ev.fuente}<br>
        <strong>Metodo:</strong> ${ev.metodo}<br>
        <strong>Confianza:</strong> ${ev.confianza}/100<br>
        <strong>Limitaciones:</strong> ${ev.limitaciones || 'Sin limitaciones declaradas'}
      </div>`).join('');
    $('resultado').hidden = false;
    $('fuentes').hidden = false;
    renderCombinedSnapshot(snapshotData, tamData, sampleData, questionnaireData, surveyImportData, surveyAnalysisData, competitionData, signalsData, simulationData, validationData, reportData);
  } catch (error) {
    $('error').textContent = error.message;
    $('error').hidden = false;
    $('mapEmpty').textContent = 'No se pudo pintar el mapa.';
  }
}

$('dep').addEventListener('change', cargarMunicipios);
$('calcular').addEventListener('click', calcular);
$('copySnapshot').addEventListener('click', async () => {
  if (!latestSnapshotText || !navigator.clipboard) return;
  await navigator.clipboard.writeText(latestSnapshotText);
  $('copySnapshot').textContent = 'Copiado';
});
cargarGeo().then(calcular).catch(error => {
  $('error').textContent = error.message;
  $('error').hidden = false;
});
</script>
</body>
</html>
"""

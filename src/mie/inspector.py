"""Panel de Inspección (visor) — página única, sin dependencias externas.

Lee la misma API pública que usará la WEBAPP (docs/03-arquitectura.md §5):
todo lo que se ve aquí, la WEBAPP puede pintarlo con su propio diseño.
La capa de mapa (GeoJSON municipal) se sumará cuando se incorporen las
geometrías; ver pendientes en docs/02-inventario-datos-bolivia.md.
"""

INSPECTOR_HTML = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MIE · Panel de Inspección</title>
<style>
  :root { --azul:#1d4ed8; --tinta:#0f172a; --gris:#64748b; --fondo:#f1f5f9; }
  * { box-sizing: border-box; }
  body { margin:0; font-family: system-ui, sans-serif; background:var(--fondo); color:var(--tinta); }
  header { background:var(--tinta); color:#fff; padding:14px 24px; }
  header h1 { margin:0; font-size:18px; }
  header p { margin:2px 0 0; font-size:13px; color:#cbd5e1; }
  main { max-width:980px; margin:24px auto; padding:0 16px; display:grid; gap:16px; }
  .card { background:#fff; border-radius:12px; padding:18px 20px; box-shadow:0 1px 3px rgb(0 0 0 / .08); }
  .card h2 { margin:0 0 12px; font-size:15px; }
  .fila { display:flex; flex-wrap:wrap; gap:12px; align-items:end; }
  label { font-size:12px; color:var(--gris); display:block; margin-bottom:4px; }
  select, input { padding:8px 10px; border:1px solid #cbd5e1; border-radius:8px; font-size:14px; min-width:130px; }
  button { background:var(--azul); color:#fff; border:0; border-radius:8px; padding:10px 18px; font-size:14px; cursor:pointer; }
  button:hover { filter:brightness(1.1); }
  .embudo { display:grid; gap:8px; }
  .paso { display:grid; grid-template-columns: 1fr auto; gap:8px; align-items:center; }
  .paso .nombre { font-size:13px; }
  .paso .conteo { font-variant-numeric: tabular-nums; font-weight:600; }
  .barra { grid-column: 1 / -1; height:14px; background:#e2e8f0; border-radius:7px; overflow:hidden; }
  .barra > div { height:100%; background:linear-gradient(90deg, var(--azul), #3b82f6); border-radius:7px; }
  .evidencia { font-size:13px; line-height:1.5; border-left:4px solid var(--azul); background:#eff6ff; padding:10px 14px; border-radius:0 8px 8px 0; }
  .pill { display:inline-block; background:var(--azul); color:#fff; border-radius:999px; padding:1px 10px; font-size:12px; }
  .error { color:#b91c1c; font-size:14px; }
  .nota { font-size:12px; color:var(--gris); }
</style>
</head>
<body>
<header>
  <h1>🧠 MIE · Panel de Inspección</h1>
  <p>Cero cajas negras: cada cifra muestra su depuración paso a paso y su fuente.</p>
</header>
<main>
  <section class="card">
    <h2>1 · Elige el lugar y los filtros (funciona para los 343 municipios)</h2>
    <div class="fila">
      <div><label>Departamento</label><select id="dep"></select></div>
      <div><label>Municipio</label><select id="mun"></select></div>
      <div><label>Edad desde</label><input id="edad1" type="number" min="0" max="110" value="5"></div>
      <div><label>Edad hasta</label><input id="edad2" type="number" min="0" max="110" value="45"></div>
      <div><label>Sexo</label><select id="sexo"><option value="">Todos</option><option value="mujer">Mujeres</option><option value="hombre">Hombres</option></select></div>
      <div><label>Área</label><select id="area"><option value="">Todas</option><option value="urbana">Urbana</option><option value="rural">Rural</option></select></div>
      <div><button id="calcular">Calcular segmento</button></div>
    </div>
    <p class="nota">Mapa interactivo: próximamente (requiere capa de límites municipales).</p>
  </section>

  <section class="card" id="resultado" hidden>
    <h2>2 · Depuración paso a paso <span class="pill" id="version"></span></h2>
    <div class="embudo" id="embudo"></div>
  </section>

  <section class="card" id="fuentes" hidden>
    <h2>3 · Evidencia (de dónde sale y qué tan confiable es)</h2>
    <div id="tarjetas"></div>
  </section>

  <p class="error" id="error" hidden></p>
</main>
<script>
const $ = id => document.getElementById(id);
const fmt = n => n.toLocaleString('es-BO');
let GEO = [];

async function cargarGeo() {
  const r = await fetch('/v1/geo');
  GEO = (await r.json()).result.departments;
  $('dep').innerHTML = GEO.map((d,i) => `<option value="${i}">${d.nombre}</option>`).join('');
  cargarMunicipios();
}
function cargarMunicipios() {
  const d = GEO[$('dep').value];
  const muns = d.provincias.flatMap(p => p.municipios.map(m => m.nombre)).sort();
  $('mun').innerHTML = muns.map(m => `<option>${m}</option>`).join('');
}
$('dep').addEventListener('change', cargarMunicipios);

async function calcular() {
  $('error').hidden = true;
  const filters = [];
  const e1 = +$('edad1').value, e2 = +$('edad2').value;
  if (e1 || e2) filters.push({variable:'edad', between:[e1, e2]});
  if ($('sexo').value) filters.push({variable:'sexo', equals:$('sexo').value});
  if ($('area').value) filters.push({variable:'area', equals:$('area').value});
  const body = {
    geo: { municipality: $('mun').value, department: GEO[$('dep').value].nombre },
    filters
  };
  const r = await fetch('/v1/segment', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify(body)
  });
  const data = await r.json();
  if (!r.ok) {
    $('error').textContent = data.detail || 'Error en la consulta';
    $('error').hidden = false;
    return;
  }
  const base = data.result.base_population || 1;
  $('embudo').innerHTML = data.result.funnel.map(p => `
    <div class="paso">
      <span class="nombre">${p.accion}</span>
      <span class="conteo">${fmt(p.conteo)}</span>
      <div class="barra"><div style="width:${Math.max(100*p.conteo/base, 0.5)}%"></div></div>
    </div>`).join('');
  $('version').textContent = data.meta.dataset_version;
  $('tarjetas').innerHTML = data.evidence.map(ev => `
    <div class="evidencia">
      <strong>Fuente:</strong> ${ev.fuente}<br>
      <strong>Método:</strong> ${ev.metodo}<br>
      <strong>Confianza:</strong> ${ev.confianza}/100<br>
      <strong>Limitaciones:</strong> ${ev.limitaciones}
    </div>`).join('');
  $('resultado').hidden = false;
  $('fuentes').hidden = false;
}
$('calcular').addEventListener('click', calcular);
cargarGeo();
</script>
</body>
</html>
"""

"""Aula MIE: modulo docente sobre metodologia de investigacion de mercados.

Panel autocontenido (HTML/CSS/JS, sin build step), pensado para que un
docente lo proyecte en clase y sus estudiantes lo repasen despues por su
cuenta (docs/07-aula-docencia.md). A diferencia del Panel de Inspeccion
(`inspector.py`, uso interno del equipo), este panel esta redactado para
estudiantes y organizado 1:1 segun el temario de un curso de investigacion
de mercados.

Llama a la misma API publica que consumiria la WEBAPP (sin rutas
privilegiadas), asi que si `AULA_ACCESS_CODE` esta definido solo protege
esta pagina, no los endpoints `/v1/*` (ver docs/03-arquitectura.md §5).
"""

AULA_LOCKED_HTML = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MIE · Aula</title>
<style>
  body { font-family: system-ui, sans-serif; background:#0f172a; color:#e2e8f0; display:grid; place-items:center; height:100vh; margin:0; }
  .box { background:#111827; border:1px solid #1f2937; border-radius:12px; padding:28px 32px; width:min(360px, 90vw); }
  h1 { font-size:16px; margin:0 0 6px; }
  p { font-size:13px; color:#94a3b8; margin:0 0 16px; }
  input { width:100%; padding:10px; border-radius:8px; border:1px solid #334155; background:#0b1220; color:#e2e8f0; font-size:14px; box-sizing:border-box; }
  button { margin-top:12px; width:100%; padding:10px; border:0; border-radius:8px; background:#2563eb; color:#fff; font-size:14px; cursor:pointer; }
</style>
</head>
<body>
  <form class="box" method="get" action="/aula">
    <h1>MIE · Aula</h1>
    <p>Ingresa el codigo que te dio tu docente.</p>
    <input name="codigo" placeholder="Codigo de acceso" autofocus>
    <button type="submit">Entrar</button>
  </form>
</body>
</html>"""


AULA_HTML = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MIE · Aula</title>
<style>
  :root {
    --azul:#4f46e5; --azul2:#7c3aed; --azul-claro:#818cf8;
    --verde:#059669; --verde2:#10b981; --rojo:#dc2626; --ambar:#d97706;
    --tinta:#0f172a; --gris:#64748b; --gris-claro:#94a3b8;
    --linea:#e5e7eb; --fondo:#f6f7fb; --suave:#eef2ff;
    --malo:#fef2f2; --bueno:#ecfdf5;
    --sombra:0 1px 2px rgba(15,23,42,.06), 0 1px 1px rgba(15,23,42,.04);
    --sombra-lg:0 12px 28px -8px rgba(79,70,229,.28), 0 4px 10px -4px rgba(79,70,229,.12);
    --radio:14px;
  }
  * { box-sizing:border-box; }
  html { scroll-behavior:smooth; }
  body { margin:0; font-family:'Segoe UI', system-ui, -apple-system, BlinkMacSystemFont, sans-serif; background:var(--fondo); color:var(--tinta); -webkit-font-smoothing:antialiased; }

  @keyframes entrada { from { opacity:0; transform:translateY(10px); } to { opacity:1; transform:translateY(0); } }
  @keyframes temaFade { from { opacity:0; transform:translateY(8px); } to { opacity:1; transform:translateY(0); } }
  @keyframes girar { to { transform:rotate(360deg); } }
  @keyframes pulso { 0%,100% { opacity:1; } 50% { opacity:.55; } }
  @keyframes brillo { 0% { background-position:0% 50%; } 100% { background-position:200% 50%; } }

  header {
    background:linear-gradient(120deg, #0b1023 0%, #1e1b4b 55%, #3730a3 120%);
    background-size:180% 180%;
    color:#fff; padding:20px 28px; position:relative; overflow:hidden;
    box-shadow:0 4px 20px rgba(30,27,75,.35);
  }
  header::after {
    content:''; position:absolute; top:-60%; right:-6%; width:360px; height:360px;
    background:radial-gradient(circle, rgba(129,140,248,.32), transparent 70%); border-radius:50%;
    pointer-events:none;
  }
  header h1 { margin:0; font-size:21px; font-weight:800; letter-spacing:-.02em; position:relative; display:flex; align-items:center; gap:8px; }
  header h1 .glow { color:#a5b4fc; }
  header p { margin:4px 0 0; font-size:13px; color:#c7d2fe; position:relative; }

  .layout { display:grid; grid-template-columns:272px 1fr; min-height:calc(100vh - 76px); }
  nav {
    background:linear-gradient(180deg, #0b1023, #111827 60%, #0b1023);
    padding:18px 13px; display:flex; flex-direction:column; gap:3px;
    position:sticky; top:0; align-self:start; height:100vh; overflow-y:auto;
  }
  nav::-webkit-scrollbar { width:6px; }
  nav::-webkit-scrollbar-thumb { background:rgba(255,255,255,.12); border-radius:999px; }
  nav button {
    text-align:left; background:transparent; border:0; color:#94a3b8; padding:10px 12px;
    border-radius:10px; font-size:12.5px; cursor:pointer; line-height:1.3;
    display:flex; align-items:center; gap:9px;
    transition:background .16s ease, color .16s ease, transform .12s ease;
  }
  nav button:hover { background:rgba(255,255,255,.07); color:#e2e8f0; transform:translateX(2px); }
  nav button.activo {
    background:linear-gradient(135deg, var(--azul), var(--azul2)); color:#fff; font-weight:700;
    box-shadow:0 6px 16px -4px rgba(79,70,229,.55);
  }
  nav button .num {
    flex-shrink:0; display:inline-flex; align-items:center; justify-content:center;
    width:21px; height:21px; border-radius:7px; background:rgba(255,255,255,.09);
    font-size:10.5px; font-weight:800;
  }
  nav button.activo .num { background:rgba(255,255,255,.28); }

  .caso-box { background:linear-gradient(160deg, #1e293b, #111827); border:1px solid rgba(255,255,255,.06); border-radius:12px; padding:12px 13px; margin-bottom:16px; }
  .caso-box p { color:#94a3b8; font-size:11px; margin:0 0 10px; line-height:1.5; }
  .caso-box button { width:100%; background:linear-gradient(135deg, var(--verde), var(--verde2)); color:#fff; text-align:center; font-weight:700; box-shadow:0 4px 14px -4px rgba(16,185,129,.5); }
  .caso-estado { font-size:11px; color:#86efac; margin-top:8px; line-height:1.5; }

  main { padding:24px 30px 60px; max-width:960px; }
  .progreso { display:flex; align-items:center; gap:10px; margin-bottom:16px; }
  .progreso .track { flex:1; height:6px; border-radius:999px; background:var(--linea); overflow:hidden; }
  .progreso .fill { height:100%; border-radius:999px; background:linear-gradient(90deg, var(--azul), var(--azul2)); transition:width .35s ease; }
  .progreso .txt { font-size:11px; color:var(--gris); font-weight:700; white-space:nowrap; }

  .tema { display:none; }
  .tema.activo { display:block; animation:temaFade .32s ease; }
  .tema h2 { font-size:21px; margin:0 0 4px; letter-spacing:-.01em; }
  .tema .subt { color:var(--gris); font-size:13px; margin:0 0 18px; line-height:1.5; }

  .leccion, .card {
    background:#fff; border:1px solid var(--linea); border-radius:var(--radio);
    padding:18px 20px; margin-bottom:16px; box-shadow:var(--sombra);
    animation:entrada .4s ease both;
  }
  .leccion { font-size:14px; line-height:1.65; }
  .leccion h3 { font-size:14px; margin:16px 0 7px; color:#312e81; }
  .leccion h3:first-child { margin-top:0; }
  .leccion ul, .leccion ol { margin:4px 0; padding-left:20px; }
  .card h3 { margin:0 0 14px; font-size:14.5px; display:flex; align-items:center; gap:8px; }

  .fila { display:flex; flex-wrap:wrap; gap:11px; align-items:end; margin-bottom:10px; }
  label { font-size:11.5px; color:var(--gris); display:block; margin-bottom:4px; font-weight:600; }
  select, input, textarea {
    padding:9px 11px; border:1.5px solid var(--linea); border-radius:9px; font-size:13px;
    min-width:140px; background:#fff; font-family:inherit; transition:border-color .15s ease, box-shadow .15s ease;
  }
  select:focus, input:focus, textarea:focus { outline:none; border-color:var(--azul-claro); box-shadow:0 0 0 3px rgba(129,140,248,.22); }
  textarea { width:100%; min-height:44px; }

  button.accion {
    background:linear-gradient(135deg, var(--azul), var(--azul2)); color:#fff; border:0;
    border-radius:9px; padding:10px 18px; font-size:13px; font-weight:700; cursor:pointer;
    box-shadow:0 3px 10px -3px rgba(79,70,229,.5); transition:transform .14s ease, box-shadow .14s ease, filter .14s ease;
  }
  button.accion:hover { transform:translateY(-1px); box-shadow:var(--sombra-lg); filter:brightness(1.05); }
  button.accion:active { transform:translateY(0); }
  button.accion:disabled { opacity:.6; cursor:wait; transform:none; }
  button.secundaria { background:linear-gradient(135deg, #334155, #1e293b); box-shadow:0 3px 10px -3px rgba(30,41,59,.5); }

  .spinner-wrap { display:flex; align-items:center; gap:10px; padding:14px 4px; color:var(--gris); font-size:12.5px; animation:entrada .2s ease both; }
  .spinner { width:20px; height:20px; border:2.5px solid var(--linea); border-top-color:var(--azul); border-radius:50%; animation:girar .65s linear infinite; flex-shrink:0; }

  .metodos { display:grid; grid-template-columns:repeat(auto-fill, minmax(262px,1fr)); gap:11px; margin-bottom:14px; }
  .metodo {
    border:1px solid var(--linea); border-radius:12px; padding:12px 13px; font-size:12px; line-height:1.5;
    background:#fbfbfe; transition:transform .15s ease, box-shadow .15s ease; animation:entrada .4s ease both;
  }
  .metodo:hover { transform:translateY(-2px); box-shadow:var(--sombra-lg); }
  .metodo.prob { border-left:4px solid var(--verde); }
  .metodo.no_prob { border-left:4px solid var(--ambar); }
  .metodo strong { display:block; font-size:13.5px; margin-bottom:3px; }
  .pill { display:inline-block; font-size:10px; font-weight:700; padding:2px 9px; border-radius:999px; margin-bottom:7px; letter-spacing:.02em; }
  .pill.prob { background:#d1fae5; color:#065f46; }
  .pill.no_prob { background:#fef3c7; color:#92400e; }

  .aviso, .ok, .conclusion {
    border-radius:0 10px 10px 0; padding:11px 14px; font-size:13px; line-height:1.55; margin-top:9px;
    animation:entrada .3s ease both;
  }
  .aviso { border-left:4px solid var(--rojo); background:var(--malo); }
  .ok { border-left:4px solid var(--verde); background:var(--bueno); }
  .conclusion { border-left:4px solid var(--azul); background:var(--suave); }

  .pasos { margin:10px 0; padding-left:0; list-style:none; counter-reset:paso; }
  .pasos li {
    font-size:13px; margin-bottom:8px; padding:9px 12px 9px 40px; position:relative;
    background:#fbfbfe; border:1px solid var(--linea); border-radius:9px; animation:entrada .3s ease both;
  }
  .pasos li::before {
    counter-increment:paso; content:counter(paso);
    position:absolute; left:9px; top:50%; transform:translateY(-50%);
    width:20px; height:20px; border-radius:7px; background:linear-gradient(135deg, var(--azul), var(--azul2));
    color:#fff; font-size:10.5px; font-weight:800; display:flex; align-items:center; justify-content:center;
  }

  .chip {
    display:inline-flex; align-items:center; background:var(--suave); color:var(--azul);
    border-radius:999px; padding:3px 10px; font-size:11px; font-weight:700; margin:2px;
    font-variant-numeric:tabular-nums;
  }
  .chip.mas { background:var(--linea); color:var(--gris); }

  .comparar { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
  @media (max-width:760px) {
    .comparar { grid-template-columns:1fr; } .layout { grid-template-columns:1fr; }
    nav { flex-direction:row; overflow-x:auto; height:auto; position:relative; flex-wrap:nowrap; }
    nav button { flex-shrink:0; }
  }
  .col-malo, .col-bueno { border-radius:var(--radio); padding:14px; animation:entrada .35s ease both; }
  .col-malo { border:1px solid #fecaca; background:var(--malo); }
  .col-bueno { border:1px solid #bbf7d0; background:var(--bueno); }
  .col-malo h4, .col-bueno h4 { margin:0 0 10px; font-size:13px; display:flex; align-items:center; gap:6px; }
  .stat-line { display:flex; justify-content:space-between; font-size:12px; padding:4px 0; border-bottom:1px dashed rgba(0,0,0,.08); }
  .stat-line span:last-child { font-weight:800; font-variant-numeric:tabular-nums; }

  table.tabla { border-collapse:separate; border-spacing:0; width:100%; font-size:12px; margin-top:9px; border-radius:9px; overflow:hidden; border:1px solid var(--linea); }
  table.tabla th, table.tabla td { border-bottom:1px solid var(--linea); border-right:1px solid var(--linea); padding:6px 8px; text-align:right; }
  table.tabla th:last-child, table.tabla td:last-child { border-right:0; }
  table.tabla th { background:var(--suave); color:#3730a3; font-weight:700; }
  table.tabla th:first-child, table.tabla td:first-child { text-align:left; }
  table.tabla tr:last-child td { border-bottom:0; }

  .json-box { max-height:280px; overflow:auto; background:#0b1023; color:#c7d2fe; border-radius:10px; padding:13px; font-size:11px; line-height:1.55; margin-top:9px; }
  .json-box code { white-space:pre-wrap; overflow-wrap:anywhere; font-family: ui-monospace, monospace; }
  .error-msg { color:var(--rojo); font-size:13px; margin:8px 0 0; font-weight:600; }
  .lista-simple { margin:8px 0; padding-left:20px; font-size:13px; line-height:1.6; }

  .marco { font-size:12.5px; color:var(--gris); margin:2px 0 0; }
  .poblacion-row { background:#fbfbfe; border:1px solid var(--linea); border-radius:10px; padding:10px; animation:entrada .25s ease both; }
</style>
</head>
<body>
<header>
  <h1><span class="glow">🧠</span> MIE · Aula</h1>
  <p>Investigacion de mercados con el motor real de MIE — mismas cifras, mismo trace, cero cajas negras.</p>
</header>
<div class="layout">
  <nav id="nav">
    <div class="caso-box">
      <p>🎲 Genera un caso de practica (encuesta ficticia con recoleccion mala y buena) para usar en los simuladores.</p>
      <button class="accion" onclick="generarCaso()">Generar caso de practica</button>
      <div class="caso-estado" id="casoEstado">Sin caso cargado todavia.</div>
    </div>
  </nav>
  <main id="content">
    <div class="progreso">
      <span class="txt" id="progTxt">Tema 1 de 11</span>
      <div class="track"><div class="fill" id="progFill" style="width:9%"></div></div>
    </div>
    <div id="contenidoTemas"></div>
  </main>
</div>
<script>
const $ = id => document.getElementById(id);
const fmt = n => Number(n ?? 0).toLocaleString('es-BO', {maximumFractionDigits:2});
let state = { practice: null };

async function api(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || data.error?.message || 'Error en la consulta');
  return data;
}

const SPINNER = '<div class="spinner-wrap"><div class="spinner"></div><span>Calculando con el motor de MIE…</span></div>';
function mostrarCargando(id) { $(id).innerHTML = SPINNER; }

const TEMAS = [
  {id:'aspectos', icono:'📚', nombre:'Aspectos de la investigacion de mercados'},
  {id:'metodologia', icono:'🧭', nombre:'Como iniciar una investigacion'},
  {id:'muestreo', icono:'🎯', nombre:'Tecnicas de muestreo'},
  {id:'muestreo-tipos', icono:'⚖️', nombre:'Probabilistico vs no probabilistico'},
  {id:'tamano-muestra', icono:'📐', nombre:'Tamano de muestra'},
  {id:'tecnicas', icono:'🔍', nombre:'Tecnicas cuantitativas y cualitativas'},
  {id:'boleta', icono:'📋', nombre:'La boleta de encuesta'},
  {id:'analisis', icono:'📊', nombre:'Analisis e interpretacion'},
  {id:'spss', icono:'💻', nombre:'Intro al analisis con SPSS'},
  {id:'descriptivo', icono:'📈', nombre:'Analisis descriptivo'},
  {id:'inferencial', icono:'🔗', nombre:'Analisis inferencial: tabulacion cruzada'},
];

function montarNav() {
  const nav = $('nav');
  TEMAS.forEach((t, i) => {
    const btn = document.createElement('button');
    btn.innerHTML = `<span class="num">${i + 1}</span><span>${t.icono} ${t.nombre}</span>`;
    btn.id = 'nav-' + t.id;
    btn.onclick = () => mostrarTema(t.id);
    nav.appendChild(btn);
  });
}

function mostrarTema(id) {
  document.querySelectorAll('.tema').forEach(el => el.classList.remove('activo'));
  document.querySelectorAll('nav button[id^="nav-"]').forEach(el => el.classList.remove('activo'));
  $('tema-' + id).classList.add('activo');
  $('nav-' + id).classList.add('activo');
  const idx = TEMAS.findIndex(t => t.id === id);
  $('progTxt').textContent = `Tema ${idx + 1} de ${TEMAS.length}`;
  $('progFill').style.width = `${((idx + 1) / TEMAS.length) * 100}%`;
  $('contenidoTemas').scrollIntoView({behavior:'smooth', block:'start'});
}

// ---------------------------------------------------------------- caso

function actualizarEstadoCaso() {
  const el = $('casoEstado');
  if (!state.practice) { el.textContent = 'Sin caso cargado todavia.'; return; }
  const d = state.practice.datasets;
  el.innerHTML = `<strong>${state.practice.nombre}</strong><br>` +
    Object.entries(d).map(([q, v]) => `${q}: n=${v.respondent_count}`).join(' · ');
}

async function generarCaso() {
  $('casoEstado').innerHTML = '<span style="display:flex; align-items:center; gap:6px"><span class="spinner" style="width:13px;height:13px;border-width:2px"></span> Generando…</span>';
  try {
    const data = await api('/v1/survey/practice-dataset', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({scenario:'mascotas_premium', quality:'ambos', respondent_count:40})
    });
    state.practice = data.result;
    localStorage.setItem('mie_aula_caso', JSON.stringify(data.result));
    actualizarEstadoCaso();
    poblarSelectsCrosstab();
  } catch (e) {
    $('casoEstado').innerHTML = `<span style="color:#fca5a5">${e.message}</span>`;
  }
}

function restaurarCaso() {
  const raw = localStorage.getItem('mie_aula_caso');
  if (raw) { try { state.practice = JSON.parse(raw); } catch (e) {} }
  actualizarEstadoCaso();
}

// ------------------------------------------------------ 1, 2, 6, 9: lecciones

function seccionLeccion(id, titulo, subt, html) {
  return `<section class="tema" id="tema-${id}"><h2>${titulo}</h2><p class="subt">${subt}</p><div class="leccion">${html}</div></section>`;
}

const LECCION_ASPECTOS = seccionLeccion('aspectos',
  '1 · Aspectos relevantes de la investigacion de mercados',
  'Que es, para que sirve y como se diferencia un estudio de mercado de una opinion.',
  `<h3>Que es investigar un mercado</h3>
   <p>Es el proceso sistematico de recolectar, registrar y analizar datos sobre un problema de
   marketing o de negocio, para reducir la incertidumbre antes de decidir: lanzar un producto,
   fijar un precio, elegir un canal o entrar a una zona nueva.</p>
   <h3>Investigacion de mercados vs. estudio de mercado</h3>
   <ul>
     <li><strong>Investigacion de mercados</strong>: la disciplina y el proceso completo (definir problema,
     diseñar, recolectar, analizar, concluir).</li>
     <li><strong>Estudio de mercado</strong>: una aplicacion concreta de esa disciplina a un caso
     especifico (ej. "estudio de mercado para comida premium para mascotas en Cochabamba").</li>
   </ul>
   <h3>Por que importa la calidad del dato</h3>
   <p>Un numero sin metodo detras no sirve para decidir: puede parecer preciso y estar completamente
   equivocado. Este panel esta armado para mostrar, con datos reales generados en vivo, la diferencia
   entre <strong>una cifra que sostiene una decision de negocio</strong> (precio, financiamiento,
   estrategia de marketing) y <strong>una cifra que solo parece un numero</strong>.</p>`
);

const LECCION_METODOLOGIA = seccionLeccion('metodologia',
  '2 · Como iniciar una investigacion de mercados',
  'La secuencia metodologica antes de salir a recolectar un solo dato.',
  `<h3>Secuencia recomendada</h3>
   <ol>
     <li>Definir el <strong>problema de decision</strong> (que decision de negocio depende de esto).</li>
     <li>Convertirlo en <strong>problema de investigacion</strong> (que preguntas responder).</li>
     <li>Definir <strong>poblacion objetivo</strong> y unidad de analisis.</li>
     <li>Elegir <strong>tecnica de muestreo</strong> (temas 3 y 4).</li>
     <li>Calcular el <strong>tamano de muestra</strong> (tema 5).</li>
     <li>Diseñar el <strong>instrumento</strong>: boleta/cuestionario (tema 7).</li>
     <li>Recolectar, <strong>analizar</strong> (temas 8, 9, 10 y 11) y concluir.</li>
   </ol>
   <h3>¿Una poblacion, dos o tres?</h3>
   <p>El error mas comun al iniciar: creer que solo hay un grupo a estudiar. Pregunta siempre
   <strong>quien usa el producto</strong> y <strong>quien decide comprarlo</strong> — a veces son
   la misma persona, a veces no.</p>
   <ul>
     <li><strong>Un grupo</strong> alcanza cuando quien usa el producto es tambien quien decide
     comprarlo (ej.: alguien que compra ropa deportiva para si mismo).</li>
     <li><strong>Dos grupos</strong> hacen falta cuando quien usa el producto NO es quien decide o
     paga (ej. de clase: tenis ortopedicos para ninos — los ninos los usan y su opinion de color/
     diseño importa, pero son los <em>padres de familia</em> quienes deciden, pagan y eligen donde
     comprar. Son dos investigaciones separadas, con su propia muestra y su propia boleta cada
     una).</li>
     <li><strong>Tres grupos o mas</strong> aparecen cuando el mismo producto llega al mercado por
     canales distintos con logicas de compra distintas (ej.: un producto que se vende a la vez a
     consumidores finales, a tiendas intermediarias y a empresas — cada canal decide diferente).</li>
   </ul>
   <div class="aviso">Error comun: mandar una sola encuesta mezclando "quien usa" y "quien compra"
   y despues no poder explicar en la defensa por que el precio o el canal no cuadra con lo que
   dijeron los usuarios. El tema 5 y el tema 7 de este panel te dejan declarar varias poblaciones
   a la vez, justo para practicar esta decision.</div>
   <h3>Caso guia de este panel</h3>
   <p>Usamos el mismo caso de todo MIE: <strong>Maria, estudiante en Cochabamba</strong>, evalua si
   lanzar una linea de comida premium para mascotas. Genera el "caso de practica" en la barra
   lateral y sigue el mismo caso a traves de los temas 3 a 11.</p>
   <h3>Una decision mala empieza mucho antes de analizar</h3>
   <p>La mayoria de "malas decisiones" de un estudio no ocurren al calcular el promedio: ocurren
   antes — al elegir mal la tecnica de muestreo, al no calcular el tamano de muestra, al redactar
   una pregunta ambigua en la boleta, al no separar tus poblaciones, o al leer mal una tabla
   cruzada. Este panel marca ese tipo de error en cada tema, no solo en los datos.</p>`
);

const LECCION_TECNICAS = seccionLeccion('tecnicas',
  '6 · Tecnicas cuantitativas y cualitativas',
  'Cuando medir con numeros y cuando explorar con profundidad.',
  `<h3>Cuantitativas</h3>
   <p>Miden con numeros para generalizar a una poblacion: encuestas estructuradas, experimentos,
   analisis de datos secundarios (censo, ventas). Responden "cuanto" y "con que frecuencia".
   Es lo que practican los temas 5, 7, 8, 10 y 11 de este panel con datos reales de MIE.</p>
   <h3>Cualitativas</h3>
   <p>Exploran en profundidad el "por que": entrevistas a profundidad, grupos focales, observacion.
   No buscan generalizar con margen de error, buscan entender motivaciones, lenguaje del cliente
   y razones detras del numero.</p>
   <table class="tabla" style="margin-top:10px">
     <tr><th>Tecnica</th><th>Que responde</th><th>Se puede generalizar con margen de error</th></tr>
     <tr><td>Encuesta estructurada</td><td>Cuanto, con que frecuencia</td><td>Si, si el muestreo es probabilistico</td></tr>
     <tr><td>Entrevista a profundidad</td><td>Por que, como lo vive el cliente</td><td>No</td></tr>
     <tr><td>Grupo focal</td><td>Reacciones, lenguaje compartido</td><td>No</td></tr>
     <tr><td>Observacion</td><td>Que hace realmente el cliente</td><td>Depende del diseño</td></tr>
   </table>
   <div class="aviso">Error comun: usar 6 entrevistas a profundidad para afirmar "el 80% del mercado
   prefiere X". Una tecnica cualitativa no calcula porcentajes representativos de la poblacion.</div>`
);

const LECCION_SPSS = seccionLeccion('spss',
  '9 · Introduccion al analisis de datos cuantitativos con SPSS',
  'Los mismos calculos de este panel, ubicados en los menus de SPSS.',
  `<p>MIE no reemplaza a SPSS: calcula lo mismo con formulas abiertas (ver el <em>trace</em> de cada
   respuesta) para que entiendas que hace SPSS por dentro antes de usarlo como caja negra.</p>
   <table class="tabla">
     <tr><th>Lo que calculas aqui</th><th>Menu equivalente en SPSS</th></tr>
     <tr><td>Tema 5 · Tamano de muestra</td><td>Se calcula antes de recolectar, no es un menu de SPSS</td></tr>
     <tr><td>Tema 10 · Media, mediana, moda, desviacion</td><td>Analizar → Estadisticos descriptivos → Frecuencias / Descriptivos</td></tr>
     <tr><td>Tema 11 · Tabulacion cruzada</td><td>Analizar → Estadisticos descriptivos → Tablas cruzadas (con Chi-cuadrado en "Estadisticos")</td></tr>
     <tr><td>Correlaciones (tema 8)</td><td>Analizar → Correlaciones → Bivariadas</td></tr>
   </table>
   <div class="ok">Practica sugerida: reproduce el resultado del tema 11 en SPSS con el mismo caso
   de practica exportado, y compara el chi-cuadrado y el p-valor.</div>`
);

// -------------------------------------------------------------- 3,4: muestreo

function seccionMuestreo() {
  return `<section class="tema" id="tema-muestreo">
    <h2>3 · Proceso de seleccion de una muestra: tecnicas de muestreo</h2>
    <p class="subt">Catalogo real de MIE y simulador: prueba una tecnica con tus propios numeros.</p>
    <div class="card"><h3>Catalogo de tecnicas</h3><div id="catalogoMuestreo" class="metodos">Cargando…</div></div>
    <div class="card">
      <h3>Simulador</h3>
      <div class="fila">
        <div><label>Tecnica</label><select id="sm_method"></select></div>
        <div><label>Poblacion (N)</label><input id="sm_pop" type="number" value="4000" min="10"></div>
        <div><label>Muestra deseada (n)</label><input id="sm_n" type="number" value="196" min="5"></div>
        <div><label>Conglomerados totales (solo conglomerados)</label><input id="sm_clusters" type="number" value="20" min="1"></div>
      </div>
      <div class="fila">
        <div style="flex:1"><label>Estratos/cuotas (solo estratificado y cuotas) — formato "Nombre:proporcion; Nombre:proporcion"</label>
          <input id="sm_strata" style="width:100%" value="Urbano:0.7; Rural:0.3"></div>
      </div>
      <button class="accion" onclick="simularMuestreo()">Simular</button>
      <div id="sm_resultado"></div>
    </div>
  </section>`;
}

async function cargarCatalogoMuestreo() {
  try {
    const data = await api('/v1/survey/sampling-methods');
    const metodos = data.result.methods;
    $('catalogoMuestreo').innerHTML = metodos.map(m => `
      <div class="metodo ${m.tipo === 'probabilistico' ? 'prob' : 'no_prob'}">
        <span class="pill ${m.tipo === 'probabilistico' ? 'prob' : 'no_prob'}">${m.tipo === 'probabilistico' ? 'Probabilistico' : 'No probabilistico'}</span>
        <strong>${m.nombre}</strong>
        <p>${m.definicion}</p>
        <p><em>Cuando usarla:</em> ${m.cuando_usarla}</p>
        <p style="color:#b91c1c"><em>Error comun:</em> ${m.error_comun}</p>
      </div>`).join('');
    $('sm_method').innerHTML = metodos.map(m => `<option value="${m.id}">${m.nombre} (${m.tipo === 'probabilistico' ? 'prob.' : 'no prob.'})</option>`).join('');
  } catch (e) {
    $('catalogoMuestreo').innerHTML = `<p class="error-msg">${e.message}</p>`;
  }
}

function parseStrata(text) {
  return text.split(';').map(p => p.trim()).filter(Boolean).map(part => {
    const [name, share] = part.split(':').map(s => s.trim());
    return {name, population_share: Number(share)};
  });
}

async function simularMuestreo() {
  const body = {
    method: $('sm_method').value,
    population_size: Number($('sm_pop').value),
    sample_size: Number($('sm_n').value),
    cluster_count: Number($('sm_clusters').value) || null,
    strata: parseStrata($('sm_strata').value),
  };
  mostrarCargando('sm_resultado');
  try {
    const data = await api('/v1/survey/sampling-method', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
    const r = data.result;
    $('sm_resultado').innerHTML = `
      <ol class="pasos">${r.procedure_steps.map(p => `<li>${p}</li>`).join('')}</ol>
      ${renderSeleccion(r)}
      ${r.representativity_warning ? `<div class="aviso">${r.representativity_warning}</div>` : '<div class="ok">✅ Tecnica probabilistica: se puede calcular un margen de error valido.</div>'}
      <div class="aviso"><strong>Error comun con esta tecnica:</strong> ${r.error_comun}</div>`;
  } catch (e) {
    $('sm_resultado').innerHTML = `<p class="error-msg">${e.message}</p>`;
  }
}

function renderSeleccion(r) {
  const s = r.selection || {};
  const p = r.parameters || {};
  let html = '';
  if (s.selected_positions) {
    html += '<p class="marco">Unidades seleccionadas (posicion en el marco muestral):</p><div>';
    html += s.selected_positions.map(n => `<span class="chip">#${n}</span>`).join('');
    if (s.truncated) html += `<span class="chip mas">+${s.selected_count - s.selected_positions.length} mas</span>`;
    html += '</div>';
  }
  if (s.strata_allocation || s.quota_allocation) {
    const alloc = s.strata_allocation || s.quota_allocation;
    html += `<table class="tabla" style="margin-top:10px">
      <tr><th>Grupo</th><th>% poblacion</th><th>Encuestas asignadas</th></tr>
      ${alloc.map(a => `<tr><td>${a.name}</td><td>${(a.population_share * 100).toFixed(1)}%</td><td>${a.assigned_sample}</td></tr>`).join('')}
      </table>`;
  }
  if (s.clusters_selected) {
    html += `<p class="marco">Conglomerados elegidos de ${p.cluster_count} (≈${p.avg_units_per_cluster} unidades cada uno):</p><div>`;
    html += s.clusters_selected.map(n => `<span class="chip">Conglomerado ${n}</span>`).join('');
    html += '</div>';
  }
  return html || '<p class="marco">Esta tecnica no selecciona al azar — ver el procedimiento arriba.</p>';
}

function seccionMuestreoTipos() {
  return `<section class="tema" id="tema-muestreo-tipos">
    <h2>4 · Muestreo probabilistico y no probabilistico</h2>
    <p class="subt">La diferencia que decide si puedes calcular un margen de error o no.</p>
    <div class="leccion">
      <h3>Probabilistico</h3>
      <p>Cada unidad de la poblacion tiene una probabilidad conocida (y distinta de cero) de ser
      seleccionada. Es el unico tipo que permite calcular un margen de error valido y generalizar
      resultados a toda la poblacion con la formula de muestra finita (tema 5).</p>
      <h3>No probabilistico</h3>
      <p>La seleccion depende de la accesibilidad, del criterio del investigador o de cuotas fijas.
      Es mas rapido y barato, pero <strong>no permite calcular un margen de error estadisticamente
      valido</strong> ni generalizar formalmente a la poblacion.</p>
      <div class="aviso">El error mas comun de un estudiante no es elegir una tecnica no
      probabilistica (a veces es la unica opcion viable) — es <strong>no decirlo</strong> y presentar
      esos resultados como si tuvieran el mismo respaldo estadistico que un muestreo aleatorio.</div>
      <p>Usa el simulador del tema 3 con tecnicas de cada grupo (ej. "Aleatorio simple" vs.
      "Por conveniencia") y compara el aviso de representatividad que devuelve cada una.</p>
    </div>
  </section>`;
}

// ------------------------------------------------ poblaciones (1, 2, 3 o mas)

function filaPoblacion(nombre, rol, tam) {
  const div = document.createElement('div');
  div.className = 'fila poblacion-row';
  div.innerHTML = `
    <div><label>Nombre del grupo</label><input class="pob-nombre" value="${nombre}"></div>
    <div><label>Rol (usuario, comprador, canal…)</label><input class="pob-rol" value="${rol}"></div>
    <div><label>Poblacion</label><input class="pob-size" type="number" min="1" value="${tam}"></div>
    <div><button type="button" class="accion secundaria" onclick="this.closest('.poblacion-row').remove()">Quitar</button></div>`;
  return div;
}

function agregarPoblacion(prefix, nombre, rol, tam) {
  $(prefix + '_poblaciones').appendChild(filaPoblacion(nombre || '', rol || '', tam || 1000));
}

function leerPoblaciones(prefix) {
  const filas = $(prefix + '_poblaciones').querySelectorAll('.poblacion-row');
  return Array.from(filas)
    .map(row => ({
      name: row.querySelector('.pob-nombre').value.trim() || 'Poblacion',
      role: row.querySelector('.pob-rol').value.trim() || null,
      population_size: Number(row.querySelector('.pob-size').value),
    }))
    .filter(p => p.population_size > 0);
}

function bloquePoblaciones(prefix) {
  return `<div id="${prefix}_poblaciones"></div>
    <button type="button" class="accion secundaria" onclick="agregarPoblacion('${prefix}', '', '', 1000)">+ Agregar otra poblacion (ej. quien decide la compra)</button>`;
}

// -------------------------------------------------------------- 5: tamano de muestra

function seccionTamanoMuestra() {
  return `<section class="tema" id="tema-tamano-muestra">
    <h2>5 · Determinacion del tamano de muestra</h2>
    <p class="subt">Formula real de MIE (n0 = z²p(1-p)/e²; ajuste por poblacion finita, mostradas juntas). Declara una o varias poblaciones como numero — la version de escritorio (Panel de Inspeccion) puede resolverlas contra el censo real de Bolivia.</p>
    <div class="card">
      ${bloquePoblaciones('ts')}
      <div class="fila" style="margin-top:10px">
        <div><label>Confianza</label><select id="ts_conf"><option value="0.90">90%</option><option value="0.95" selected>95%</option><option value="0.99">99%</option></select></div>
        <div><label>Margen de error</label><input id="ts_margen" type="number" value="0.05" step="0.01"></div>
      </div>
      <button class="accion" onclick="calcularTamanoMuestra()">Calcular</button>
      <div id="ts_resultado"></div>
    </div>
  </section>`;
}

function inicializarPoblacionesPorDefecto() {
  agregarPoblacion('ts', 'Poblacion objetivo', '', 12000);
  agregarPoblacion('bo', 'Poblacion objetivo', '', 12000);
}

function tarjetaResultadoPoblacion(item) {
  return `<div style="margin-bottom:10px; border-bottom:1px solid #e5e7eb; padding-bottom:8px">
    <strong style="font-size:13px">${item.name}${item.role ? ` (${item.role})` : ''}</strong>
    <div class="stat-line"><span>Poblacion declarada</span><span>${fmt(item.population_size)}</span></div>
    <div class="stat-line"><span>Encuestas completas necesarias (finita)</span><span>${fmt(item.sample.completed_responses_required)}</span></div>
    <div class="stat-line"><span>Estimado con poblacion infinita</span><span>${fmt(item.sample.infinite_population_estimate)}</span></div>
    <div class="stat-line"><span>Invitaciones sugeridas</span><span>${fmt(item.sample.invitations_required)}</span></div>
    <p style="font-size:12px; margin:6px 0 0">${item.sample.comparison_note}</p>
  </div>`;
}

async function calcularTamanoMuestra() {
  const populations = leerPoblaciones('ts');
  if (!populations.length) { $('ts_resultado').innerHTML = '<p class="error-msg">Agrega al menos una poblacion.</p>'; return; }
  const body = {
    populations,
    confidence_level: Number($('ts_conf').value),
    margin_error: Number($('ts_margen').value),
    expected_proportion: 0.5,
    expected_response_rate: 0.7,
  };
  mostrarCargando('ts_resultado');
  try {
    const data = await api('/v1/survey/sample-size-quick', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
    const r = data.result;
    $('ts_resultado').innerHTML = `
      <div class="conclusion">🧭 ${r.guidance}</div>
      ${r.results.map(tarjetaResultadoPoblacion).join('')}`;
  } catch (e) {
    $('ts_resultado').innerHTML = `<p class="error-msg">${e.message}</p>`;
  }
}

// -------------------------------------------------------------- 7: boleta

function seccionBoleta() {
  return `<section class="tema" id="tema-boleta">
    <h2>7 · La boleta de encuesta</h2>
    <p class="subt">MIE genera un cuestionario por cada poblacion que declares, con la razon de cada pregunta.</p>
    <div class="card">
      ${bloquePoblaciones('bo')}
      <div class="fila" style="margin-top:10px">
        <div><label>Zona (texto libre)</label><input id="bo_mun" value="tu zona objetivo"></div>
        <div><label><input type="checkbox" id="bo_sensible"> Tema sensible (usar preguntas indirectas)</label></div>
      </div>
      <div class="fila">
        <div style="flex:1"><label>Objetivo del estudio</label><input id="bo_obj" style="width:100%" value="Validar demanda de comida premium para mascotas"></div>
      </div>
      <div class="fila">
        <div style="flex:1"><label>Idea de negocio</label><input id="bo_idea" style="width:100%" value="Linea de comida premium para mascotas con ingredientes locales"></div>
      </div>
      <button class="accion" onclick="generarBoleta()">Generar boleta</button>
      <div id="bo_resultado"></div>
    </div>
  </section>`;
}

async function generarBoleta() {
  const populations = leerPoblaciones('bo');
  if (!populations.length) { $('bo_resultado').innerHTML = '<p class="error-msg">Agrega al menos una poblacion.</p>'; return; }
  const body = {
    populations,
    location_label: $('bo_mun').value,
    objective: $('bo_obj').value,
    business_idea: $('bo_idea').value,
    sensitive_topic: $('bo_sensible').checked,
  };
  mostrarCargando('bo_resultado');
  try {
    const data = await api('/v1/survey/generate-quick', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
    const r = data.result;
    $('bo_resultado').innerHTML = `
      <div class="conclusion">🧭 ${r.guidance}</div>
      ${r.results.map(item => `
        <div class="card" style="margin-top:10px">
          <h3>${item.name}${item.role ? ` (${item.role})` : ''}</h3>
          <div class="stat-line"><span>Preguntas generadas</span><span>${item.question_count}</span></div>
          <div class="stat-line"><span>Muestra requerida</span><span>${fmt(item.sample.completed_responses_required)}</span></div>
          ${item.blocks.map(b => `
            <div style="margin-top:10px"><strong>${b.title || b.name || 'Bloque'}</strong>
              <ol class="pasos">${(b.questions || []).map(q => `<li>${q.text}${q.rationale ? ` <em style="color:#64748b">(${q.rationale})</em>` : ''}</li>`).join('')}</ol>
            </div>`).join('')}
        </div>`).join('')}`;
  } catch (e) {
    $('bo_resultado').innerHTML = `<p class="error-msg">${e.message}</p>`;
  }
}

// -------------------------------------------------------------- 8: analisis general

function seccionAnalisis() {
  return `<section class="tema" id="tema-analisis">
    <h2>8 · Analisis e interpretacion de informacion</h2>
    <p class="subt">Usa el caso de practica (barra lateral) para analizar respuestas reales del ejercicio.</p>
    <div class="card">
      <div class="fila">
        <div><label>Escenario</label><select id="an_calidad"><option value="bueno">Recoleccion buena</option><option value="malo">Recoleccion mala</option></select></div>
      </div>
      <button class="accion" onclick="analizarCaso()">Analizar</button>
      <div id="an_resultado"></div>
    </div>
  </section>`;
}

async function analizarUnaCalidad(calidad) {
  const dataset = state.practice.datasets[calidad];
  return api('/v1/survey/analyze', {
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({survey_id: dataset.survey_id, responses: dataset.responses, questions: state.practice.questions}),
  });
}

async function analizarCaso() {
  if (!state.practice) { $('an_resultado').innerHTML = '<p class="error-msg">Primero genera el caso de practica.</p>'; return; }
  mostrarCargando('an_resultado');
  try {
    const data = await analizarUnaCalidad($('an_calidad').value);
    const r = data.result;
    $('an_resultado').innerHTML = `
      <div class="stat-line"><span>Respuestas</span><span>${r.response_count}</span></div>
      <div class="stat-line"><span>Completitud</span><span>${(r.completeness.answer_rate * 100).toFixed(1)}%</span></div>
      <p><strong>Hallazgos:</strong></p>
      <ul class="lista-simple">${r.key_findings.map(f => `<li>${f}</li>`).join('')}</ul>
      <p><strong>Correlaciones numericas:</strong></p>
      <ul class="lista-simple">${r.correlations.length ? r.correlations.map(c => `<li>${c.left} × ${c.right}: r=${c.pearson} (n=${c.n})</li>`).join('') : '<li>Sin correlaciones numericas suficientes.</li>'}</ul>`;
  } catch (e) {
    $('an_resultado').innerHTML = `<p class="error-msg">${e.message}</p>`;
  }
}

// -------------------------------------------------------------- 10: descriptivo

function seccionDescriptivo() {
  return `<section class="tema" id="tema-descriptivo">
    <h2>10 · Analisis descriptivo: tendencia central y dispersion</h2>
    <p class="subt">Media, mediana, moda y desviacion estandar — comparadas entre una recoleccion mala y una buena.</p>
    <div class="card">
      <button class="accion" onclick="compararDescriptivo()">Comparar escenarios (malo vs bueno)</button>
      <button class="accion secundaria" onclick="verImpactoEstudio()">Ver impacto en el estudio (sello de calidad)</button>
      <div id="desc_resultado"></div>
      <div id="desc_impacto"></div>
    </div>
  </section>`;
}

function tarjetaNumerica(pregunta, analysis) {
  const s = analysis.summary;
  if (!s) return `<p style="font-size:12px">${pregunta}: sin datos numericos.</p>`;
  return `<div style="margin-bottom:10px">
    <strong style="font-size:12px">${analysis.text || pregunta}</strong>
    <div class="stat-line"><span>Media</span><span>${s.average}</span></div>
    <div class="stat-line"><span>Mediana</span><span>${s.median}</span></div>
    <div class="stat-line"><span>Moda</span><span>${s.mode ?? 'sin moda clara'}</span></div>
    <div class="stat-line"><span>Desviacion estandar</span><span>${s.stdev ?? '—'}</span></div>
    <div class="stat-line"><span>Coef. de variacion</span><span>${s.coefficient_of_variation ?? '—'}</span></div>
    <p style="font-size:12px; margin:6px 0 0">${s.interpretation}</p>
  </div>`;
}

async function compararDescriptivo() {
  if (!state.practice) { $('desc_resultado').innerHTML = '<p class="error-msg">Primero genera el caso de practica.</p>'; return; }
  mostrarCargando('desc_resultado');
  try {
    const [malo, bueno] = await Promise.all([analizarUnaCalidad('malo'), analizarUnaCalidad('bueno')]);
    const cat = (data, id) => data.result.questions.find(q => q.id === id) || {};
    const preguntas = ['precio_similar', 'precio_dispuesto', 'interes_compra'];
    $('desc_resultado').innerHTML = `
      <div class="comparar">
        <div class="col-malo"><h4>Recoleccion mala</h4>${preguntas.map(p => tarjetaNumerica(p, cat(malo, p))).join('')}</div>
        <div class="col-bueno"><h4>Recoleccion buena</h4>${preguntas.map(p => tarjetaNumerica(p, cat(bueno, p))).join('')}</div>
      </div>
      <div class="conclusion">${state.practice.comparacion ? state.practice.comparacion.conclusion : ''}</div>`;
  } catch (e) {
    $('desc_resultado').innerHTML = `<p class="error-msg">${e.message}</p>`;
  }
}

async function verImpactoEstudio() {
  if (!state.practice) { $('desc_impacto').innerHTML = '<p class="error-msg">Primero genera el caso de practica.</p>'; return; }
  mostrarCargando('desc_impacto');
  try {
    const resultados = {};
    for (const calidad of ['malo', 'bueno']) {
      const analisis = (await analizarUnaCalidad(calidad)).result;
      const precio = analisis.questions.find(q => q.id === 'precio_dispuesto');
      const confiable = precio && precio.summary && precio.summary.decision_reliability === 'alta';
      const body = {
        hypothesis: 'El precio sugerido por la encuesta sostiene una decision de lanzamiento.',
        evidence: [{
          title: `Encuesta de precio (${calidad})`,
          source_type: 'survey',
          confidence_score: confiable ? 90 : 30,
          supports: !!confiable,
          weight: 1,
        }],
        methodology_checks: {
          has_survey_sample: calidad === 'bueno',
          has_survey_analysis: true,
          has_traceability: true,
          no_personal_data: true,
        },
      };
      const data = await api('/v1/validation', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(body)});
      resultados[calidad] = data.result;
    }
    $('desc_impacto').innerHTML = `
      <div class="comparar" style="margin-top:14px">
        <div class="col-malo"><h4>Sello de calidad — recoleccion mala</h4>
          <div style="font-size:28px; font-weight:800">${resultados.malo.score}/100</div>
          <p style="font-size:12px">${resultados.malo.verdict}</p></div>
        <div class="col-bueno"><h4>Sello de calidad — recoleccion buena</h4>
          <div style="font-size:28px; font-weight:800">${resultados.bueno.score}/100</div>
          <p style="font-size:12px">${resultados.bueno.verdict}</p></div>
      </div>
      <p style="font-size:12px; color:#64748b; margin-top:8px">El sello de calidad (tema del "sello 0-100" en /v1/validation) penaliza la falta de muestreo calculado y la evidencia poco confiable — la misma logica que ya viste en las medidas de dispersion.</p>`;
  } catch (e) {
    $('desc_impacto').innerHTML = `<p class="error-msg">${e.message}</p>`;
  }
}

// -------------------------------------------------------------- 11: inferencial

function seccionInferencial() {
  return `<section class="tema" id="tema-inferencial">
    <h2>11 · Analisis inferencial: tabulacion cruzada</h2>
    <p class="subt">Tabla de contingencia, chi-cuadrado, grados de libertad, p-valor y Cramer's V.</p>
    <div class="card">
      <div class="fila">
        <div><label>Variable fila</label><select id="ct_fila"></select></div>
        <div><label>Variable columna</label><select id="ct_columna"></select></div>
      </div>
      <button class="accion" onclick="compararCrosstab()">Comparar escenarios (malo vs bueno)</button>
      <div id="ct_resultado"></div>
    </div>
  </section>`;
}

function poblarSelectsCrosstab() {
  if (!state.practice) return;
  const opciones = state.practice.questions
    .filter(q => ['single_choice', 'multi_choice', 'scale_1_5'].includes(q.type))
    .map(q => `<option value="${q.id}">${q.text}</option>`).join('');
  $('ct_fila').innerHTML = opciones;
  $('ct_columna').innerHTML = opciones;
  if (state.practice.questions.some(q => q.id === 'canal_preferido')) $('ct_fila').value = 'canal_preferido';
  if (state.practice.questions.some(q => q.id === 'genero')) $('ct_columna').value = 'genero';
}

function tablaContingencia(r) {
  const cols = r.column_categories;
  return `<table class="tabla">
    <tr><th></th>${cols.map(c => `<th>${c}</th>`).join('')}<th>Total</th></tr>
    ${r.table.map(row => `<tr><th>${row.category}</th>${cols.map(c => `<td>${row.counts[c]}</td>`).join('')}<td>${row.row_total}</td></tr>`).join('')}
    <tr><th>Total</th>${cols.map(c => `<td>${r.column_totals[c]}</td>`).join('')}<td>${r.grand_total}</td></tr>
  </table>`;
}

function bloqueCrosstab(titulo, r) {
  return `<h4>${titulo}</h4>
    ${tablaContingencia(r)}
    <div class="stat-line"><span>Chi-cuadrado</span><span>${r.chi_square}</span></div>
    <div class="stat-line"><span>Grados de libertad</span><span>${r.degrees_of_freedom}</span></div>
    <div class="stat-line"><span>p-valor</span><span>${r.p_value}</span></div>
    <div class="stat-line"><span>Cramer's V</span><span>${r.cramers_v ?? '—'}</span></div>
    <p style="font-size:12px; margin:6px 0 0">${r.interpretation}</p>
    ${r.warnings.map(w => `<div class="aviso">${w}</div>`).join('')}`;
}

async function compararCrosstab() {
  if (!state.practice) { $('ct_resultado').innerHTML = '<p class="error-msg">Primero genera el caso de practica.</p>'; return; }
  const rowQ = $('ct_fila').value, colQ = $('ct_columna').value;
  if (!rowQ || !colQ) { $('ct_resultado').innerHTML = '<p class="error-msg">Elige variable fila y columna.</p>'; return; }
  mostrarCargando('ct_resultado');
  try {
    const pedir = calidad => {
      const dataset = state.practice.datasets[calidad];
      return api('/v1/survey/crosstab', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({survey_id: dataset.survey_id, responses: dataset.responses, questions: state.practice.questions, row_question: rowQ, column_question: colQ}),
      });
    };
    const [malo, bueno] = await Promise.all([pedir('malo'), pedir('bueno')]);
    $('ct_resultado').innerHTML = `
      <div class="comparar">
        <div class="col-malo">${bloqueCrosstab('Recoleccion mala', malo.result)}</div>
        <div class="col-bueno">${bloqueCrosstab('Recoleccion buena', bueno.result)}</div>
      </div>
      <p style="font-size:12px; color:#64748b; margin-top:10px"><strong>Errores comunes al leer una tabla cruzada:</strong></p>
      <ul class="lista-simple">${malo.result.malas_decisiones_comunes.map(m => `<li>${m}</li>`).join('')}</ul>`;
  } catch (e) {
    $('ct_resultado').innerHTML = `<p class="error-msg">${e.message}</p>`;
  }
}

// -------------------------------------------------------------- boot

function render() {
  $('contenidoTemas').innerHTML = [
    LECCION_ASPECTOS,
    LECCION_METODOLOGIA,
    seccionMuestreo(),
    seccionMuestreoTipos(),
    seccionTamanoMuestra(),
    LECCION_TECNICAS,
    seccionBoleta(),
    seccionAnalisis(),
    LECCION_SPSS,
    seccionDescriptivo(),
    seccionInferencial(),
  ].join('');
}

montarNav();
render();
inicializarPoblacionesPorDefecto();
mostrarTema('aspectos');
restaurarCaso();
cargarCatalogoMuestreo();
poblarSelectsCrosstab();
</script>
</body>
</html>"""

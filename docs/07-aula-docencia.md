# Aula MIE — módulo docente

> Acompaña a `03-arquitectura.md`. Describe `/aula`, el panel pensado para
> enseñar un curso de investigación de mercados con el motor real de MIE,
> no para el equipo interno (eso es `/inspector`, ver `03-arquitectura.md` §5).

## 1. Qué es y qué no es

`/aula` es un panel HTML/CSS/JS autocontenido, servido por MIE (sin build
step, mismo patrón que `/inspector`), organizado 1:1 según un temario de
investigación de mercados. Sirve para dos cosas:

1. **Enseñar**: el docente lo proyecta en clase y explica cada tema con
   cálculos reales de MIE (no diapositivas estáticas).
2. **Practicar**: los estudiantes vuelven a `/aula` por su cuenta despues
   de clase y repiten los simuladores con sus propios parámetros.

No es un LMS: no hay cuentas de estudiante, no hay calificación
automática, no hay progreso guardado por persona. El único estado que
persiste es el "caso de práctica" generado, guardado en el `localStorage`
del navegador de quien lo abre.

## 2. Temario ↔ motor de MIE

| # | Tema | Motor detrás | Tipo |
|---|---|---|---|
| 1 | Aspectos relevantes de la investigación de mercados | — | Lección |
| 2 | Cómo iniciar una investigación — metodología | — | Lección (caso guía "María, Cochabamba") |
| 3 | Técnicas de muestreo | `GET /v1/survey/sampling-methods`, `POST /v1/survey/sampling-method` | Simulador |
| 4 | Muestreo probabilístico y no probabilístico | mismo motor que el tema 3 | Lección + simulador |
| 5 | Determinación del tamaño de muestra | `POST /v1/survey/sample-size-quick` | Simulador |
| 6 | Técnicas cuantitativas y cualitativas | — | Lección comparativa |
| 7 | La boleta de encuesta | `POST /v1/survey/generate-quick` | Simulador |
| 8 | Análisis e interpretación de información | `POST /v1/survey/analyze` | Simulador |
| 9 | Introducción al análisis con SPSS | — | Lección-puente (equivalencias de menú) |
| 10 | Análisis descriptivo: tendencia central y dispersión | `POST /v1/survey/analyze` (bloque `summary` por pregunta) | Simulador + comparación |
| 11 | Análisis inferencial: tabulación cruzada | `POST /v1/survey/crosstab` | Simulador + comparación |

## 3. La lógica pedagógica: mala decisión vs buena decisión

El hilo conductor del panel no es "aquí está la fórmula", es **mostrar
cuándo una cifra sirve para decidir y cuándo no** — precio, viabilidad
financiera, estrategia de marketing. Cada motor nuevo trae su propio
catálogo de errores típicos, no sólo el generador de datos:

- **Muestreo** (`/v1/survey/sampling-methods`): cada técnica trae un
  campo `error_comun` — la forma más frecuente de aplicarla mal (ej.
  estratificar con estratos definidos después de ver resultados, o
  presentar una muestra por conveniencia con un margen de error que no le
  corresponde).
- **Tabulación cruzada** (`/v1/survey/crosstab`): devuelve
  `malas_decisiones_comunes` (confundir asociación con causalidad, ignorar
  celdas con frecuencia esperada menor a 5, sobreinterpretar con muestra
  chica) más advertencias calculadas en el momento sobre la tabla real.
- **Análisis descriptivo** (`/v1/survey/analyze`): cada pregunta numérica
  trae `decision_reliability` (`alta`/`baja`) según el coeficiente de
  variación — un veredicto explícito de si media/mediana/moda alcanzan
  para decidir. Aplica a cualquier dataset, no sólo al de práctica.

Los temas 5 y 7 **no dependen del censo real de Bolivia**: piden la
población objetivo como número simple (`population_size` o una lista
`populations`), igual que ya hace el simulador de muestreo del tema 3.
Esto es deliberado — ver §8: así el Aula entero funciona igual en la
computadora del docente, en la red local o publicado en internet, sin
necesitar los microdatos censales pesados. La versión geo-real
(`POST /v1/survey/sample-size` y
`POST /v1/survey/generate`, que sí resuelven un municipio contra el censo)
sigue existiendo y la usa el Panel de Inspección (`/inspector`), pensado
para la versión de escritorio con datos descargados.

## 4. Poblaciones múltiples, finita/infinita y la falacia de mayorías

Estos tres puntos vienen directamente de clases grabadas del docente
(`docs/07-aula-docencia.md` se actualiza con lo que realmente se enseña, no
al revés):

- **Una, dos o tres poblaciones**: `POST /v1/survey/sample-size-quick` y
  `POST /v1/survey/generate-quick` aceptan `populations: [{name, role,
  population_size}, ...]` en vez de un solo `population_size`. El caso de
  clase (tenis ortopédicos: los niños usan, los padres compran y pagan) se
  practica declarando dos poblaciones — cada una recibe su propia muestra
  y su propia boleta. El campo `guidance` de la respuesta explica cuándo
  hacen falta 1, 2 o 3+ grupos, con los mismos ejemplos que se enseñan en
  clase (tema 2 del panel).
- **Finita e infinita, siempre juntas**: `_sample_size_formula` calcula
  ambas y las devuelve una al lado de la otra (`completed_responses_required`
  vs `infinite_population_estimate`) más un `comparison_note` explicando
  que casi siempre son similares — la justificación importa más que
  acertar el umbral exacto de un autor.
- **La falacia de "mayoría + mayoría"**: `POST /v1/survey/crosstab` detecta
  cuándo la categoría mayoritaria de una pregunta y la categoría
  mayoritaria de otra no necesariamente se solapan (el ejemplo de clase:
  la mayoría encuestada son mujeres y la mayoría dijo que compraría, pero
  eso no prueba que la mayoría de compradoras sean mujeres comprando para
  sí mismas). Cuando la detecta, la agrega a `warnings` con los nombres de
  categoría reales de esa tabla, no un texto genérico.
- **Preguntas indirectas para temas sensibles**: `POST /v1/survey/generate-quick`
  acepta `sensitive_topic: true`, que cambia dos preguntas del bloque de
  interés por su versión indirecta (pregunta por lo que percibe del
  entorno en vez de exponer directamente al encuestado) — la técnica que
  se enseña para estudios de imagen, salud o autoestima.

## 5. Caso de práctica pareado (malo/bueno)

`POST /v1/survey/practice-dataset` genera respuestas sintéticas de encuesta
para el caso guía ("María, comida premium para mascotas, Cochabamba"), en
pares de escenario sobre la misma pregunta de negocio:

- `quality=malo`: muestreo por conveniencia, muestra chica, alta
  dispersión y algo de dato faltante — a propósito, para que media,
  mediana y moda no coincidan.
- `quality=bueno`: muestra calculada, baja dispersión — para que esas
  mismas medidas converjan en un número defendible.
- `quality=ambos` (el que usa el botón "Generar caso de práctica" del
  panel): pide los dos de una vez y devuelve `comparacion.conclusion`, la
  frase que conecta la estadística con la decisión de negocio.

El resultado es compatible tal cual con `/v1/survey/analyze` y
`/v1/survey/crosstab` (no hace falta pasar por `/v1/survey/import`).

## 6. Cómo correrlo en clase

Con doble clic en `Abrir Aula MIE.bat` (Windows): levanta MIE en la red
local (`0.0.0.0`, no sólo `127.0.0.1`) e imprime dos links — el tuyo
(`127.0.0.1`) y el de tus estudiantes (tu IP de red). Compártelo con quien
esté en la misma red (WiFi del aula). Para cerrar el servidor, usa
`Cerrar Panel MIE.bat` (funciona igual para ambos paneles).

Manual (cualquier SO):

```bash
.venv/bin/uvicorn mie.main:app --host 0.0.0.0 --port 8800
# Tuyo:          http://127.0.0.1:8800/aula
# Estudiantes:   http://<tu-ip-de-red>:8800/aula
```

Esto sigue siendo "red local del aula": MIE no publica nada en internet,
igual que declara el README para `/inspector`.

## 7. Acceso opcional con código

`/aula` es de acceso libre por defecto (como el resto de la API pública de
MIE — sin rutas privilegiadas, ver `03-arquitectura.md` §5). Si quieres
evitar que cualquiera en la misma red abra el link durante la clase,
define la variable de entorno `AULA_ACCESS_CODE` antes de arrancar MIE:

```bash
AULA_ACCESS_CODE=clase123 .venv/bin/uvicorn mie.main:app --host 0.0.0.0 --port 8800
```

Con el código definido, `/aula` pide `?codigo=...` (un campo simple en
pantalla) antes de mostrar contenido. **El código sólo protege la página**,
no los endpoints `/v1/*`: esos siguen siendo la misma API pública que
usaría la WEBAPP, así que protegerlos individualmente rompería el
principio de "sin rutas privilegiadas" del panel.

## 8. Publicar en internet (Vercel)

Para que los estudiantes entren desde cualquier lugar (no sólo la WiFi del
aula), el Aula se puede publicar como sitio público en Vercel — el mismo
código FastAPI corre ahí como función serverless, sin cambiar nada del
panel.

Archivos que ya están listos en el repo para esto:

- `api/index.py` — entrypoint ASGI que Vercel detecta solo (importa `app`
  desde `mie.main`, agregando `src/` al `sys.path`).
- `vercel.json` — build con `@vercel/python` y todas las rutas apuntando a
  ese entrypoint.
- `requirements.txt` (en la raíz) — dependencias mínimas para el deploy:
  `fastapi`, `pydantic`, `duckdb` (sin `uvicorn`; Vercel sirve el ASGI
  directo).

Pasos (los hace el docente/dueño del repo, requieren su cuenta — no se
pueden automatizar desde aquí):

1. Entrar a [vercel.com](https://vercel.com) e iniciar sesión con la
   cuenta de GitHub que tiene este repo.
2. "Add New…" → "Project" → elegir
   `RonMarty2/market-intelligence-engine`.
3. Framework Preset: "Other" (Vercel detecta `vercel.json` solo).
4. Deploy. Cada push a `main` vuelve a publicar automáticamente.
5. Vercel asigna una URL tipo `market-intelligence-engine-xxxx.vercel.app`
   (o el nombre que el docente le ponga al proyecto). El link para
   estudiantes es esa URL + `/estudiante` (alias de `/aula`, mismo
   contenido, pensado para compartir).
6. Opcional: definir `AULA_ACCESS_CODE` en Vercel → Project Settings →
   Environment Variables, si se quiere pedir un código antes de entrar
   (ver §7). Sin esa variable, la versión pública queda abierta a
   cualquiera con el link — a diferencia de la red local del aula, esto
   **sí es internet público**, así que conviene definir un código si el
   contenido no debe ser totalmente abierto.

**Diferencia con la versión de escritorio**: la versión pública en Vercel
no trae los microdatos censales de Bolivia (están en `.gitignore`, pesan
cientos de MB). El Aula funciona igual de completa porque ya no depende de
ellos (§3), pero `/inspector` y los endpoints censales (`/v1/population`,
`/v1/census/*`, mapas, TAM/SAM/SOM) devuelven error sin datos — esos siguen
siendo exclusivos de la versión que corre el docente con
`Abrir Panel MIE.bat` y los microdatos descargados.

## 9. Fuera de alcance (por ahora)

- Cuentas de estudiante, progreso guardado por persona, calificación
  automática — esto es un simulador/demo, no un LMS.
- Motor propio para técnicas cualitativas (entrevistas, grupos focales):
  el tema 6 queda como lección comparativa.
- Subir una encuesta real completa desde el panel: hoy `/aula` sólo opera
  sobre el caso de práctica sintético; una encuesta real se analiza vía
  API con `/v1/survey/import` + `/v1/survey/analyze` (ver `05-contratos-api.md`).

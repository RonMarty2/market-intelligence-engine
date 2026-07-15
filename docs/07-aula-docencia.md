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
| 5 | Determinación del tamaño de muestra | `POST /v1/survey/sample-size` | Simulador |
| 6 | Técnicas cuantitativas y cualitativas | — | Lección comparativa |
| 7 | La boleta de encuesta | `POST /v1/survey/generate` | Simulador |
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

## 4. Caso de práctica pareado (malo/bueno)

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

## 5. Cómo correrlo en clase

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

## 6. Acceso opcional con código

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

## 7. Fuera de alcance (por ahora)

- Cuentas de estudiante, progreso guardado por persona, calificación
  automática — esto es un simulador/demo, no un LMS.
- Motor propio para técnicas cualitativas (entrevistas, grupos focales):
  el tema 6 queda como lección comparativa.
- Subir una encuesta real completa desde el panel: hoy `/aula` sólo opera
  sobre el caso de práctica sintético; una encuesta real se analiza vía
  API con `/v1/survey/import` + `/v1/survey/analyze` (ver `05-contratos-api.md`).

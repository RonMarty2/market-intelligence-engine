# Inventario de Datos de Bolivia — y diseño de nuestro propio "censosbo"

> Documento de planificación en lenguaje claro. Versión para revisión y aprobación.
> Objetivo: tener **dominio propio** sobre los datos censales de Bolivia,
> como base del módulo de Censo y Demografía de MIE.

---

## 1. La idea en corto

Lab TecnoSocial demostró con su proyecto **censosbo** que los censos de
Bolivia se pueden organizar en un formato moderno y consultable. Nosotros
haremos lo mismo, pero **como infraestructura propia de MIE**: nuestra copia,
nuestro proceso de actualización y nuestro servicio de consulta, hecho a la
medida de la WEBAPP.

Tres hechos lo hacen posible y legal:

1. **Los datos son públicos**: pertenecen al Estado boliviano y el INE los
   publica para libre uso. Nadie es dueño de los datos.
2. **censosbo tiene licencia MIT**: permite usar su trabajo incluso
   comercialmente, con la única condición de dar atribución (crédito a
   Lab TecnoSocial / Alex Ojeda Copa).
3. **Su proceso es replicable**: descargar del INE, limpiar, convertir a un
   formato eficiente. Es ingeniería de datos, no un secreto.

## 2. Qué existe hoy (verificado)

### 2.1. INE — la fuente oficial

- **Censos de Población y Vivienda**: 1976, 1992, 2001, 2012 y 2024.
- Portales: `cpv2024.ine.gob.bo` (Censo 2024) y `censo.ine.gob.bo` /
  `ine.gob.bo` (censos históricos y bases de datos).
- ⚠️ El sitio del INE **bloquea el acceso automatizado** (verificado:
  responde 403 a herramientas). La descarga inicial deberá hacerse
  manualmente o con acuerdos; esto refuerza el valor de tener copia propia.

### 2.2. censosbo (Lab TecnoSocial) — el atajo legal

Verificado directamente en su repositorio:

- **Licencia**: MIT (uso comercial permitido con atribución).
- **Autor**: Alex Ojeda Copa, Lab TecnoSocial.
- **Contenido publicado** (archivos Parquet comprimidos, en GitHub Releases):

| Censo | Archivos publicados | Contenido |
|---|---|---|
| CPV-2024 | 15 | personas, viviendas, emigración |
| 2012 | 11 | personas, viviendas |
| 2001 | 11 | personas, viviendas |
| 1992 | 10 | personas, viviendas |
| 1976 | 6 | personas, viviendas |

- **Censo 2024**: más de **11 millones de registros individuales** con
  **118 variables** (edad, sexo, educación, ocupación, características de
  vivienda, etc.).
- **Nivel geográfico**: departamento (9), provincia y **municipio (343)** en
  el catálogo CPV-2024 usado por MIE. La capa cartográfica actual cubre 9
  departamentos y **339 municipios**; 4 municipios especiales/TIOC no tienen
  geometría en la fuente disponible.
- **Extras**: diccionarios de variables, funciones de comparación entre
  censos, etiquetado de códigos a texto.

### 2.3. Otras fuentes públicas a evaluar (siguiente ronda)

| Fuente | Para qué sirve | Estado |
|---|---|---|
| **Encuesta de Hogares (INE)** | **Ingresos** — el censo NO pregunta ingresos; esta encuesta anual sí | Por verificar acceso y formato |
| GeoBolivia | Mapas y capas geográficas oficiales | Por verificar |
| Datos Abiertos Bolivia / Ciudatos | Datasets urbanos y temáticos | Por verificar |
| UDAPE | Indicadores socioeconómicos agregados | Por verificar |

## 3. Limitaciones honestas de los datos censales

Importan porque definen qué puede prometer el producto:

1. **El censo no tiene ingresos.** La segmentación por ingreso deberá
   estimarse vía educación + ocupación (proxy) o con la Encuesta de Hogares.
   El sistema lo dirá con transparencia: "estimado, confianza media".
2. **El censo no tiene estilos de vida ni hábitos** (psicográfico y
   conductual). Eso saldrá de las encuestas propias del estudiante y de las
   señales digitales — exactamente como prevé el plan general.
3. **Nivel de detalle por debajo de municipio** (distrito, zona): el
   microdato público confirmado llega a municipio. Si existe apertura por
   zona censal, hay que verificarlo con los archivos del INE en mano.
4. **El censo es una foto cada ~12 años.** Para años intermedios se usarán
   proyecciones oficiales del INE cuando existan, siempre etiquetadas como
   proyección.

## 4. Diseño: nuestro propio censosbo, en dos etapas

### Etapa 1 — Arrancar con su trabajo (semanas, no meses)

1. Descargar los archivos Parquet publicados por censosbo.
2. Guardarlos en **nuestro propio almacenamiento** (ya no dependemos de que
   su repositorio siga en línea).
3. Construir nuestro **servicio de consulta**: recibe preguntas tipo
   *"mujeres de 20 a 35 años, con educación superior, en Cochabamba"* y
   responde el conteo con **fuente (INE), censo (año), método y confianza**.
4. Atribución visible a Lab TecnoSocial en la documentación (condición MIT).

**Resultado**: el módulo de Censo y Demografía funciona con datos reales de
los 5 censos, y la WEBAPP ya puede consultarlo.

### Etapa 2 — Dominio total (proceso propio desde el INE)

1. Obtener los archivos **originales** del INE (descarga manual o acuerdo).
2. Construir nuestro propio proceso de limpieza y estandarización,
   documentado paso a paso.
3. **Validar contra cifras oficiales**: nuestros totales por departamento y
   municipio deben cuadrar con los publicados por el INE. Esa validación es
   parte del producto (es lo que hace defendible cada número).
4. Versionar los datos: cada respuesta de MIE registra **qué versión** de la
   base la respaldó.
5. Documentar la receta para repetirla con **Perú, Chile y Argentina**.

**Resultado**: independencia total de terceros y capacidad de expandir a
otros países con el mismo proceso.

## 5. Cómo se conecta con el resto de MIE

- El módulo de **Demografía** consulta esta base para poblaciones y segmentos.
- El módulo de **TAM/SAM/SOM** parte de esos segmentos para calcular mercado.
- El **Núcleo de Evidencia** guarda cada consulta como evidencia con fuente
  "Censo INE [año]" y confianza alta (95, según la escala del spec).
- La **Inferencia proxy** combina censo + otras fuentes cuando el dato
  directo no existe (ej.: tenencia de mascotas).

## 6. Pendientes de verificación (checklist)

- [ ] Descargar y revisar los Parquet de censosbo: confirmar variables
      exactas y nivel geográfico real de cada censo
- [ ] Verificar manualmente qué publica el INE del CPV-2024 (formatos, nivel
      de detalle, condiciones de uso)
- [ ] Encuesta de Hogares: acceso, años disponibles, variables de ingreso
- [ ] Tamaño total de los datos y costo aproximado de almacenamiento propio
- [ ] Texto de atribución a Lab TecnoSocial (cumplimiento MIT)

## 7. Créditos y fuentes

- Datos originales: **Instituto Nacional de Estadística (INE), Bolivia** —
  Censos de Población y Vivienda 1976, 1992, 2001, 2012 y 2024.
- Trabajo de organización previa: **censosbo**, Lab TecnoSocial
  (Alex Ojeda Copa), licencia MIT —
  https://github.com/lab-tecnosocial/censosbo

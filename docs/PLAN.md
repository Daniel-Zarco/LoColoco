# LoColoco — Plan de proyecto

| Campo | Valor |
|---|---|
| Documento | `docs/PLAN.md` |
| Versión | 0.3 — decisiones D-05, D-08, D-09, D-10, D-15, D-16 y D-26 cerradas |
| Fecha | 2026-10-26 |
| Estado | P0–P7 implementados; P8 fuera del MVP |
| Alcance | Requisitos, fases, dependencias, riesgos y criterios de aceptación |
| Implementación | Ninguna. Este documento no incluye código ni instala dependencias |

> LoColoco redistribuye mobiliario sobre planos de viviendas existentes mediante geometría y optimización. La "inteligencia" del MVP es determinista y explicable (Shapely + OR-Tools CP-SAT); la entrada inicial es JSON canónico con editor visual SVG. La importación automática de DXF/PDF y la IA entrenada —reconocimiento de planos y valoración de distribuciones— quedan fuera del MVP y se planifican en P8.

---

## 1. Resumen ejecutivo

LoColoco importa un plano amueblado, permite ajustar el mobiliario con un editor visual, seleccionar una o dos habitaciones y genera hasta 3 propuestas distintas de redistribución (3 por defecto) sin modificar paredes, habitaciones ni muebles bloqueados durante la generación. Cada alternativa debe ser geométricamente válida, estar puntuada y explicada, y poder aceptarse como una nueva versión del plano.

La arquitectura propuesta es un monorepositorio modular con:

- **Angular + TypeScript + SVG** para la interfaz (importación, editor visual, visor, selección, configuración, comparación y aceptación).
- **FastAPI + Python** como API y capa de aplicación.
- **PostgreSQL con JSONB**, sin PostGIS en el MVP, con versionado inmutable de planos.
- **Shapely** para validación geométrica y **OR-Tools (CP-SAT)** para la optimización combinatoria, en un **solver independiente**.
- **Docker Compose** para ejecución local.
- **PyTorch** reservado para una fase futura de reconocimiento de planos y valoración de distribuciones, aislado del núcleo.

Decisiones clave del MVP:

1. El contrato de plano es un **JSON canónico en milímetros enteros**; es la única fuente de verdad entre importación, editor, solver, API y UI.
2. El **solver es una librería pura e independiente** (sin HTTP ni base de datos), basada en Shapely + OR-Tools CP-SAT.
3. Las versiones de plano son **inmutables**; las alternativas son propuestas y solo se convierten en versión al aceptarse.
4. La validación geométrica es **obligatoria e independiente del solver**: dimensiones, colisiones y circulación deben pasar el validador antes de publicar.
5. La importación inicial es **JSON canónico + editor visual de mobiliario**; la importación automática de **DXF/PDF** se pospone a fases posteriores. El editor no modifica muros, huecos ni habitaciones.
6. El MVP es un **prototipo local sin autenticación**, 100 % local y sin coste: software libre, sin APIs de IA de pago, sin GPU ni servicios cloud.
7. La primera versión se limita a **habitaciones y muebles rectangulares**, con rotaciones de 90°.
8. Se generan **hasta 3 propuestas distintas** mediante un **umbral geométrico configurable**; la puntuación usa pesos fijos **35 % circulación, 30 % espacio libre, 25 % funcionalidad y 10 % equilibrio visual**; los **muebles bloqueados son inamovibles**.
9. Los límites del MVP son **configurables**, con defaults de **10 habitaciones y 50 muebles** por plano; el solver trabaja sobre **1–2 habitaciones** seleccionadas.
10. El **catálogo es un JSON propio** de mobiliario genérico, con dimensiones por instancia editables.
11. La **IA entrenada** se reserva para reconocimiento de planos y valoración de distribuciones, nunca para sustituir al validador ni al solver.

Éxito del MVP: un usuario puede importar un plano válido, ajustar el mobiliario con el editor, obtener hasta 3 propuestas distintas en menos de 60 s (p95), compararlas con su puntuación y aceptar una sin que cambien paredes, habitaciones ni muebles bloqueados.

---

## 2. Problema y propuesta de valor

Redistribuir muebles en una vivienda existente exige medir, probar y descartar combinaciones que no caben, bloquean puertas o dejan pasillos inutilizables. Las herramientas actuales suelen ser manuales (CAD) o generativas sin garantías geométricas.

LoColoco aporta:

- **Garantías**: toda propuesta cumple restricciones duras verificadas de forma independiente.
- **Control**: el usuario bloquea lo que no quiere mover y limita el alcance a una o dos habitaciones.
- **Opciones**: hasta 3 propuestas distintas, no una única respuesta.
- **Explicabilidad**: puntuación desglosada y lista de movimientos por alternativa.
- **Privacidad**: procesamiento local, sin subir planos a terceros.
- **Coste inicial cero**: todo el stack es software libre y se ejecuta en el equipo del usuario.

---

## 3. Alcance

### 3.1 MVP geométrico (incluido)

- Importación de un **formato canónico JSON** de plano amueblado (paredes, habitaciones, huecos, muebles, bloqueos).
- **Editor visual SVG de mobiliario** en Angular: seleccionar, mover, rotar en pasos de 90°, bloquear, editar medidas y deshacer/rehacer. **Muros, huecos y geometría de habitaciones no son editables**; solo se editan muebles existentes.
- **Catálogo JSON propio** de mobiliario genérico rectangular, con dimensiones y clearances editables; sin catálogos comerciales.
- Validación de esquema y de geometría al importar y al guardar; errores con ruta de campo.
- Límites configurables con defaults de **10 habitaciones y 50 muebles** por plano.
- Visor 2D con capas (habitaciones, paredes, huecos, muebles), zoom y leyenda.
- Selección de **1 o 2 habitaciones** (tercera selección rechazada con mensaje).
- Bloqueo/desbloqueo de muebles individuales; los bloqueados son **inamovibles** durante la generación.
- Redistribución dentro de las habitaciones seleccionadas.
- Intercambio de muebles entre las **dos** habitaciones seleccionadas (modo `swap`).
- **Validación obligatoria** de dimensiones, contención, colisiones, huecos de puerta, pasillo mínimo, circulación y compatibilidad por tipo de estancia.
- Restricciones ergonómicas configurables con **valores provisionales**: pasillo 600 mm, puerta 800×800 mm, acceso a ventana 300 mm, tolerancias 10 mm/1 mm² y clearances del catálogo.
- Generación de **hasta 3 propuestas distintas** (3 por defecto) separadas por un **umbral geométrico configurable**.
- **Puntuación ponderada fija**: circulación 35 %, espacio libre 30 %, funcionalidad 25 % y equilibrio visual 10 %.
- **Procesamiento asíncrono** mediante worker + PostgreSQL, con polling y cancelación.
- Puntuación desglosada, lista de movimientos y diagnóstico de infactibilidad.
- Aceptación de una alternativa como **nueva versión inmutable** del plano.
- Exportación del plano canónico resultante.
- Historial básico de versiones y alternativas.
- **Prototipo local de un usuario, sin autenticación.**
- Primera versión limitada a **habitaciones y muebles rectangulares** con rotaciones de 90°.

### 3.2 Importación automática e IA entrenada (futura, fuera del MVP)

- Importación automática de **DXF/PDF** y reconocimiento de planos desde imagen/PDF: muros, habitaciones, puertas/ventanas y mobiliario.
- Vectorización al mismo JSON canónico y corrección humana asistida.
- Detección/clasificación de muebles y sugerencia de catálogo.
- **Valoración de distribuciones**: modelo aprendido que sugiere ranking o pesos a partir de aceptaciones/rechazos, siempre como asistencia explicable y revisable.
- Inferencia local (CPU/ONNX), sin APIs de pago.

### 3.3 Fuera de alcance (explícito)

- Modificar paredes, huecos o la geometría/uso de habitaciones desde el editor o durante una redistribución; la estructura solo cambia importando un JSON canónico nuevo.
- Añadir o eliminar muebles en el MVP; el editor solo modifica poses, medidas y bloqueos de muebles existentes.
- Importación automática DXF/PDF en el MVP; se pospone a P8.
- Entrenamiento o uso de modelos de IA para decidir la distribución en el MVP.
- Renderizado 3D fotorrealista, AR/VR o recorridos.
- Recomendación de compra, precios o catálogos comerciales.
- Colaboración multiusuario en tiempo real.
- Aplicación móvil nativa.
- Cualquier API de IA de pago, cloud GPU o servicio SaaS obligatorio.
- Cuentas, autenticación y multiusuario en el MVP.

### 3.4 Comparativa MVP vs. IA

| Capacidad | MVP geométrico | Fase IA futura |
|---|---|---|
| Entrada del plano | JSON canónico + editor de mobiliario | JSON + importación automática DXF/PDF |
| Detección de paredes/habitaciones | Manual sobre JSON; estructura de solo lectura | Segmentación entrenada |
| Detección de muebles | Catálogo JSON genérico y editor visual | Instance segmentation + clasificación |
| Edición del plano | Seleccionar/mover/rotar/bloquear/medir muebles; sin muros ni huecos | HITL sobre el reconocimiento |
| Motor de decisión | OR-Tools CP-SAT + reglas geométricas | Igual, con valoración/ranking asistido por modelo |
| Puntuación | Pesos fijos 35/30/25/10 | Igual + valoración sugerida |
| Valoración de distribución | Scoring determinista y explicable | Modelo aprendido como sugerencia, nunca decisión automática |
| Garantía geométrica | Validador independiente obligatorio | Igual (la IA nunca sustituye al validador) |
| Datos de entrenamiento | No requiere | Dataset con licencia revisada |
| Hardware | CPU | CPU; GPU opcional para entrenar |
| Coste | 0 € | 0 € en inferencia local; entrenamiento con recursos gratuitos limitados |

---

## 4. Requisitos

### 4.1 Funcionales

| ID | Requisito | Prioridad | Fase |
|---|---|---|---|
| RF-01 | Importar un plano amueblado en JSON canónico y validarlo | Must | P1 |
| RF-02 | Editor visual SVG de mobiliario: seleccionar, mover, rotar, bloquear, editar medidas y undo/redo; muros, huecos y habitaciones de solo lectura; guardar versión hija | Must | P5 |
| RF-03 | Visualizar el plano en 2D con capas y medidas | Must | P5 |
| RF-04 | Seleccionar una o dos habitaciones | Must | P5 |
| RF-05 | Bloquear y desbloquear muebles; los bloqueados son inamovibles | Must | P5 |
| RF-06 | Redistribuir muebles dentro de las habitaciones seleccionadas | Must | P3/P6 |
| RF-07 | Intercambiar todos los muebles no bloqueados entre las dos habitaciones seleccionadas; los bloqueados permanecen inmutables | Must | P6 |
| RF-08 | No modificar paredes, huecos ni límites de habitación durante una redistribución | Must | P2/P3 |
| RF-09 | Validar dimensiones, contención, colisiones, accesos, circulación y compatibilidad | Must | P2 |
| RF-10 | Generar hasta 3 propuestas distintas (3 por defecto) separadas por un umbral geométrico configurable | Must | P3 |
| RF-11 | Aplicar puntuación fija: circulación 35 %, espacio libre 30 %, funcionalidad 25 %, equilibrio visual 10 % | Must | P3 |
| RF-12 | Mostrar puntuación desglosada y movimientos por propuesta | Must | P3/P5 |
| RF-13 | Aceptar una alternativa y crear una nueva versión | Must | P4/P5 |
| RF-14 | Exportar el plano canónico | Should | P6 |
| RF-15 | Consultar versiones e historial de redistribuciones | Should | P4/P5 |
| RF-16 | Diagnosticar por qué no hay solución | Must | P3/P5 |
| RF-17 | Cancelar una generación en curso | Should | P4 |
| RF-18 | Importar automáticamente DXF/PDF y reconocer planos con IA (futuro) | Could | P8 |
| RF-19 | Cargar un catálogo JSON propio de mobiliario genérico y permitir editar dimensiones por instancia | Must | P1/P5 |
| RF-20 | Aplicar límites configurables de 10 habitaciones y 50 muebles por plano (defaults) | Must | P1/P4 |

### 4.2 No funcionales

| ID | Requisito | Objetivo medible |
|---|---|---|
| RNF-01 | Corrección geométrica | 100 % de alternativas publicadas pasan el validador independiente |
| RNF-02 | Determinismo | Misma entrada + misma versión de solver + semilla fija y sin timeout ⇒ resultado idéntico |
| RNF-03 | Rendimiento API | p95 < 300 ms en endpoints no-solver (excluida generación) |
| RNF-04 | Rendimiento solver | p95 ≤ 60 s y tope duro ≤ 120 s para el plano de referencia (≤ 50 muebles móviles) |
| RNF-05 | Explicabilidad | Toda alternativa incluye desglose de puntuación y movimientos |
| RNF-06 | Privacidad | Sin telemetría ni subida a terceros; datos en local |
| RNF-07 | Portabilidad | `docker compose up` en Windows/Linux/macOS con Docker Desktop |
| RNF-08 | Mantenibilidad | Núcleo de dominio sin dependencias de infraestructura; cobertura ≥ 80 % en dominio/geometría/solver |
| RNF-09 | Licencias | Solo dependencias OSS con licencias permisivas y compatibles |
| RNF-10 | Accesibilidad | Navegación por teclado en selección y comparación; contraste AA |
| RNF-11 | Internacionalización | Español primero; textos externalizados desde P5 |
| RNF-12 | Seguridad | Validación estricta de entrada, límites de tamaño, sin ejecución de código |
| RNF-13 | Escala de plano | Defaults configurables: ≤ 10 habitaciones y ≤ 50 muebles por plano; solver sobre 1–2 habitaciones |
| RNF-14 | Reproducibilidad de artefactos | Alternativas persistidas; aceptadas inmutables |
| RNF-15 | Coste operativo | 0 €; ejecución local, GitHub Actions gratuito en repo público |
| RNF-16 | Prototipo sin autenticación | API ligada a localhost/compose; sin cuentas, sesiones ni permisos |
| RNF-17 | Geometría del MVP | Solo habitaciones rectangulares alineadas a ejes y muebles rectangulares con rotaciones de 90° |
| RNF-18 | Procesamiento asíncrono | Generación vía worker + PostgreSQL; API responde `202` y la UI hace polling |

### 4.3 Invariantes del sistema

- **I-01** Las paredes, huecos y polígonos de habitación no cambian durante una alternativa ni desde el editor; solo cambian importando un JSON canónico nuevo.
- **I-02** Un mueble bloqueado conserva exactamente su pose (centro, tamaño, rotación) y su habitación; no se desbloquea automáticamente.
- **I-03** Todo mueble móvil queda íntegramente dentro de una habitación permitida.
- **I-04** Dos muebles no se solapan por encima de la tolerancia definida.
- **I-05** Las zonas de acceso de puertas, la circulación y los pasillos mínimos configurados se respetan.
- **I-06** Un mueble no se asigna a una habitación incompatible según su tipo/catálogo.
- **I-07** Toda alternativa publicada ha pasado el validador independiente de dimensiones, colisiones y circulación.
- **I-08** Aceptar una alternativa solo crea una versión hija de la versión base; nunca muta versiones previas.
- **I-09** Las rotaciones del MVP pertenecen a `{0, 90, 180, 270}` grados.
- **I-10** Toda medida se almacena en milímetros enteros; no se usan flotantes como fuente de verdad.
- **I-11** En el MVP, las habitaciones son rectángulos alineados a los ejes y los muebles tienen footprint rectangular.
- **I-12** El editor visual solo edita muebles existentes (pose, medidas, bloqueo) y nunca modifica muros, huecos ni habitaciones; guarda una versión hija validada.
- **I-13** Los límites por defecto del MVP son 10 habitaciones y 50 muebles, configurables por instalación.
- **I-14** La puntuación publicada usa pesos fijos 35/30/25/10 y suma 100 %.
- **I-15** Dos propuestas son distintas si superan el umbral geométrico configurable; si no se alcanza, se devuelven menos propuestas con motivo.

---

## 5. Supuestos y restricciones

### 5.1 Supuestos

- **S-01** El usuario dispone de un plano medido en JSON canónico; después puede ajustar el mobiliario con el editor visual. La extracción automática desde imágenes o CAD no es requisito del MVP.
- **S-02** Las dimensiones del catálogo JSON son genéricas y editables por instancia; el usuario puede corregirlas.
- **S-03** "Sin modificar paredes ni habitaciones" incluye no mover puertas/ventanas, no cambiar la geometría de las estancias y no editarlas desde el editor; la estructura solo cambia importando un JSON nuevo.
- **S-04** Una alternativa válida puede no ser estéticamente ideal; la puntuación ordena, no garantiza gusto.
- **S-05** El usuario acepta que el solver puede devolver menos de 3 propuestas si no se alcanza el umbral geométrico de diversidad.
- **S-06** Un único usuario local por instalación en el MVP, sin autenticación.
- **S-07** El plano de referencia para rendimiento es una vivienda de 2–4 habitaciones con 20–40 muebles móviles.
- **S-08** En el MVP todas las habitaciones son rectangulares y alineadas a los ejes; los planos irregulares quedan para fases posteriores.
- **S-09** DXF/PDF automáticos, reconocimiento de planos y valoración de distribuciones con IA no son requisitos del MVP.
- **S-10** El catálogo es un JSON propio, versionado y de mobiliario genérico; no se usan catálogos comerciales.
- **S-11** Los límites por defecto son 10 habitaciones y 50 muebles por plano, configurables por instalación.
- **S-12** Los valores ergonómicos por defecto son provisionales y configurables; no se presentan como estándar universal.

### 5.2 Restricciones de proyecto

- **C-01** Presupuesto inicial: **0 €**.
- **C-02** Prohibidas las APIs de IA de pago y los servicios cloud obligatorios.
- **C-03** Solo software libre/open source con licencias revisadas.
- **C-04** Esta fase es **solo documentación**: no implementar funcionalidades ni instalar dependencias.
- **C-05** No se harán commits ni pushes en esta tarea.
- **C-06** El MVP debe ejecutarse en CPU; no se asume GPU.
- **C-07** El alcance del solver se limita a 1–2 habitaciones por ejecución.
- **C-08** No se usarán planos de terceros con derechos sin licencia; los fixtures serán sintéticos o propios.
- **C-09** El MVP solo admite habitaciones rectangulares alineadas a ejes, muebles rectangulares y rotaciones de 90°.
- **C-10** La entrada inicial es JSON canónico + editor visual de mobiliario; DXF/PDF automáticos se posponen a P8.
- **C-11** El prototipo es local y sin autenticación; no se expone a red pública.
- **C-12** El editor no modifica muros, huecos ni habitaciones; solo muebles existentes.
- **C-13** La generación es siempre asíncrona (worker + PostgreSQL); no hay ejecución síncrona del solver en la API.
- **C-14** La puntuación del MVP es fija 35/30/25/10; no hay perfiles alternativos.
- **C-15** El catálogo es un JSON propio y versionado; las dimensiones se editan por instancia.
- **C-16** Los límites 10/50 y los umbrales ergonómicos/diversidad son configurables con defaults documentados.

---

## 6. Fases de desarrollo

### 6.1 Vista general

| Fase | Objetivo | Depende de | Esfuerzo indicativo* | Criterio de salida |
|---|---|---|---|---|
| **P0** Fundamentos | Repo, convenciones, Docker base, CI, ADRs | — | 1 semana | `docker compose` levanta esqueletos y CI verde |
| **P1** Contrato de plano | JSON canónico, modelos, esquema, fixtures, importador JSON | P0 | 2 semanas | Importación y validación de esquema con tests |
| **P2** Motor geométrico | Shapely: áreas útiles, colisiones, clearances, validador | P1 | 2–3 semanas | Validador independiente con suite de casos |
| **P3** Solver y alternativas | Candidatos, CP-SAT, scoring fijo, diversidad geométrica, diagnóstico | P2 | 4 semanas | Hasta 3 propuestas válidas y deterministas en fixtures |
| **P4** API y persistencia | FastAPI, PostgreSQL + JSONB sin PostGIS, versiones, cola de jobs, sin auth | P1, P3 | 2 semanas | Flujo completo vía API con tests de integración |
| **P5** UI Angular + SVG | Importar, editor visual, visor, selección, configuración, comparar, aceptar | P4 | 4 semanas | Flujo e2e completo en navegador |
| **P6** Dos habitaciones y pulido | Modo swap, bloqueos, export, historial | P5 | 2 semanas | Intercambio entre 2 habitaciones validado |
| **P7** Endurecimiento | Rendimiento, UX de fallo, accesibilidad, seguridad | P6 | 2 semanas | Criterios de aceptación MVP cumplidos |
| **P8** Importación automática e IA (futura) | DXF/PDF automáticos, reconocimiento de planos, valoración de distribuciones y HITL | P7 | 10–18 semanas | Go/no-go según licencias y métricas |

\* Esfuerzo para una persona a tiempo completo; incluye pruebas y documentación, no incluye imprevistos. Rango total MVP: **20–24 semanas** con buffer. El editor visual añade alcance a P5; P8 no forma parte del MVP.

### 6.2 Dependencias

```mermaid
flowchart LR
  P0["P0 Fundamentos"] --> P1["P1 Contrato de plano"]
  P1 --> P2["P2 Motor geométrico"]
  P2 --> P3["P3 Solver y alternativas"]
  P1 --> P4["P4 API y persistencia"]
  P3 --> P4
  P4 --> P5["P5 UI Angular + SVG"]
  P3 --> P5
  P5 --> P6["P6 Dos habitaciones y pulido"]
  P6 --> P7["P7 Endurecimiento"]
  P7 --> P8["P8 Importación automática e IA"]
```

Camino crítico: **P0 → P1 → P2 → P3 → P4 → P5 → P6 → P7**.

Posibles solapamientos:

- P4 puede empezar tras P1 con mocks del solver y cerrarse cuando P3 estabilice su interfaz.
- P5 puede comenzar con el contrato OpenAPI, el render SVG y datos mock antes de que P4 termine.
- La preparación de licencias/datasets de P8 puede investigarse en paralelo sin implementar.

### 6.3 Detalle por fase

#### P0 — Fundamentos

- Estructura de monorepositorio, convenciones de ramas y estilo.
- Esqueletos vacíos de API, worker y web; Dockerfiles y `compose` sin lógica.
- CI mínimo: lint, typecheck, tests vacíos.
- ADRs iniciales y plantillas de issue/PR.
- Catálogo de licencias aceptadas.
- **Salida:** entorno reproducible y pipeline verde; sin funcionalidad de negocio.

#### P1 — Contrato de plano

- Especificación del JSON canónico versionado (`schemaVersion`), con habitaciones rectangulares en el MVP.
- Catálogo JSON propio y versionado de mobiliario genérico, con esquema y dimensiones editables por instancia.
- Modelos de dominio y validación de esquema; límites configurables 10/50.
- Importador JSON (sin DXF/PDF) y fixtures sintéticos (estudio, piso de 2 habitaciones).
- Hash canónico para versiones.
- **Salida:** un plano de ejemplo se importa, valida y reexporta idéntico (round-trip); el catálogo se carga y valida.

#### P2 — Motor geométrico

- Sistema de coordenadas, cuantización, utilidades de poses y validación de rectángulos alineados a ejes.
- Área útil por habitación (inset por espesor de muro), obstáculos fijos y zonas de puerta.
- Detección de solapes OBB/AABB, contención y clearances.
- Catálogo de reglas duras/blandas y validador independiente de dimensiones, colisiones y circulación.
- Restricciones ergonómicas configurables con valores provisionales explícitos (pasillo, puerta, clearances, ventana).
- Métricas: área libre, pasillo mínimo, conectividad.
- **Salida:** validador con suite de casos válidos/inválidos y pruebas de propiedad; rechazo explícito de habitaciones no rectangulares en el MVP.

#### P3 — Solver y alternativas

- **Solver independiente** (librería pura, sin HTTP ni BD) con Shapely + OR-Tools CP-SAT.
- Generación de candidatos por mueble rectangular, rotaciones de 90° y grafo de conflictos.
- Modelo CP-SAT con puntuación fija 35 % circulación, 30 % espacio libre, 25 % funcionalidad y 10 % equilibrio visual.
- Corte de diversidad geométrico configurable (desplazamiento medio entre propuestas) para hasta 3 propuestas distintas.
- Validación posterior obligatoria y diagnóstico de infactibilidad/timeout.
- Límites configurables 10/50 y presupuesto de tiempo.
- **Salida:** fixtures con soluciones conocidas; bloqueados inamovibles; determinismo verificado sin timeout; informe de puntuaciones y diversidad.

#### P4 — API y persistencia

- Esquema **PostgreSQL + JSONB, sin PostGIS**, migraciones y repositorios; catálogo JSON cargado y versionado.
- Endpoints REST, versionado de planos, endpoint de guardado del editor y límites configurables.
- **Jobs asíncronos**: worker + PostgreSQL con cola, cancelación y reintentos; prototipo local **sin autenticación**.
- Aceptación de alternativa con revalidación y control de concurrencia.
- **Salida:** flujo importar/editar → generar en worker → consultar → aceptar por API con tests de integración.

#### P5 — UI Angular + SVG

- Cliente API generado desde OpenAPI; prototipo local sin login.
- **Editor visual SVG de mobiliario**: seleccionar, mover, rotar en pasos de 90°, bloquear, editar medidas (ancho/fondo/alto), undo/redo y guardado como versión hija. Muros, huecos y habitaciones de solo lectura.
- Visor SVG con capas, zoom y selección de habitaciones.
- Configuración: bloqueos, hasta 3 propuestas, umbral de diversidad y límites/umbrales visibles.
- Progreso con polling y cancelación; jobs asíncronos.
- Comparación de alternativas, diff de movimientos y aceptación.
- **Salida:** flujo e2e en navegador: importar → editar mobiliario → seleccionar → generar → comparar → aceptar.

#### P6 — Dos habitaciones y pulido

**Estado: completado.** Ver `docs/P6-STATUS.md`.

- Modo `swap` con intercambio bidireccional completo, compatibilidades, capacidad y validación de circulación.
- Exportación del plano canónico.
- Historial de versiones y pulido de bloqueos.
- **Salida:** intercambio validado y export round-trip; sin importación DXF/PDF (P8).

#### P7 — Endurecimiento

**Estado: completado.** Ver `docs/P7-STATUS.md`.

- Optimización de candidatos/solver y pruebas de carga.
- UX de errores e infactibilidad accionable.
- Accesibilidad, i18n, seguridad de entrada y escaneo de dependencias.
- Documentación de usuario y operación.
- **Salida:** criterios de aceptación del apartado 10 cumplidos.

#### P8 — Importación automática e IA (futura, opcional)

- Estudio de viabilidad y licencias de datasets/modelos.
- Importación automática **DXF/PDF** y pipeline imagen → muros/habitaciones/huecos/muebles → JSON canónico.
- Corrección humana y umbrales de confianza.
- **Valoración de distribuciones** con modelo aprendido, como ranking o pesos sugeridos y siempre explicable/revisable.
- Evaluación con métricas y comparación contra entrada manual.
- **Salida:** go/no-go; nunca bloquea al MVP ni sustituye al validador.

---

## 7. Backlog por épicas

| Épica | Contenido | Fase |
|---|---|---|
| E-01 Fundaciones | Repo, CI, Docker, ADRs, licencias | P0 |
| E-02 Contrato de plano | Esquema, modelos, import JSON, catálogo JSON, fixtures, hash | P1 |
| E-03 Geometría | Áreas útiles, colisiones, clearances, conectividad | P2 |
| E-04 Validación | Catálogo de reglas, ergonomía configurable, validador, informes | P2 |
| E-05 Optimización | Candidatos, CP-SAT, objetivo con pesos fijos 35/30/25/10 | P3 |
| E-06 Alternativas | Diversidad geométrica, ranking, explicabilidad, diagnóstico | P3 |
| E-07 Persistencia | Tablas, migraciones, repositorios, versiones | P4 |
| E-08 API y jobs | Endpoints, cola asíncrona, cancelación, errores | P4 |
| E-09 Editor y visor | Editor SVG de mobiliario, render por capas, zoom, medidas | P5 |
| E-10 Configuración | Selección, bloqueos, opciones de generación | P5 |
| E-11 Comparación | Tarjetas, diff, puntuaciones, aceptar | P5 |
| E-12 Swap | Dos habitaciones, compatibilidad, coste | P6 |
| E-13 Export y versiones | Export JSON, historial, round-trip | P6 |
| E-14 Calidad | Rendimiento, accesibilidad, seguridad, docs | P7 |
| E-15 Importación automática e IA | DXF/PDF, reconocimiento de planos, valoración de distribuciones, HITL | P8 |

---

## 8. Calidad y pruebas

### 8.1 Estrategia

- **Unitarias**: dominio, geometría, scoring, candidatos; sin base de datos ni HTTP.
- **Propiedad (Hypothesis)**: invariantes geométricas (no solape, contención, idempotencia del hash).
- **Golden/fixtures**: planos sintéticos con soluciones conocidas y casos infactibles.
- **Contrato**: validación OpenAPI y deriva del cliente TypeScript generado.
- **Integración**: API + PostgreSQL real (contenedor) + worker; jobs asíncronos y cancelación.
- **E2E**: Playwright sobre el flujo completo; editor (mover/rotar/bloquear/medir/undo-redo) y muros/huecos de solo lectura.
- **Catálogo**: esquema JSON, versionado, dimensiones por instancia y catálogo desconocido.
- **Límites**: 10 habitaciones/50 muebles por defecto, valores configurables y rechazo al superarlos.
- **Scoring**: cuatro componentes con pesos 35/30/25/10 y suma 100 %.
- **Ergonomía**: defaults provisionales, override de configuración y rechazo de valores inválidos.
- **Diversidad**: umbral geométrico por defecto, override y retorno de menos propuestas con motivo.
- **Rendimiento**: benchmark de solver y endpoints con presupuesto por caso.
- **Seguridad**: validación de entradas, límites de tamaño, escaneo de dependencias.

### 8.2 Puertas de calidad (por fase)

1. Lint y formato sin errores.
2. Tipado estricto sin errores (`tsc`, `mypy`/`pyright`).
3. Tests unitarios/integración verdes.
4. Contrato y esquema sin deriva.
5. Cobertura ≥ 80 % en dominio/geometría/solver.
6. Sin secretos ni datos personales en el repositorio.
7. Documentación y ADR actualizados.

### 8.3 Fixtures y datos

- Planos **sintéticos** propios (estudio, 2 habitaciones, 3 habitaciones) con medidas plausibles y habitaciones rectangulares.
- Casos límite: mueble que no cabe, puerta bloqueada, pasillo insuficiente, muebles bloqueados incompatibles, habitación no rectangular rechazada.
- Límites: plano con 10 habitaciones/50 muebles aceptado; 11/51 rechazado; configuración reducida aplicada.
- Catálogo JSON válido/inválido, `catalogVersion` incompatible y dimensiones de instancia distintas de las del catálogo.
- Jobs: 202, transición queued→running→succeeded, cancelación y reintento transitorio.
- Round-trip del editor: mover/rotar/medir/bloquear y undo/redo; guardar conserva hash si no cambia y crea versión hija si cambia; muros/huecos no editables.
- No se usarán planos reales de terceros sin permiso.

---

## 9. Riesgos

| ID | Riesgo | Prob. | Impacto | Mitigación | Fase |
|---|---|---|---|---|---|
| R-01 | Explosión combinatoria; el solver no termina | Alta | Alto | Candidatos acotados, grafo de conflictos, presupuesto de tiempo, alcance 1–2 habitaciones | P3 |
| R-02 | Rotación libre inmanejable | Alta | Medio | Limitar a 0/90/180/270 en el MVP | P2/P3 |
| R-03 | Reglas ergonómicas subjetivas o mal definidas | Alta | Medio | Configuración JSON con valores provisionales explícitos, validación de rangos y revisión en P7 | P2 |
| R-04 | Planos de entrada incompletos o mal medidos | Alta | Alto | Validación estricta, errores claros, fixtures y editor de mobiliario | P1/P5 |
| R-05 | Modo swap de dos habitaciones demasiado difícil | Media | Alto | Intercambio completo obligatorio, compatibilidad por tipo, capacidad y diagnóstico de inviabilidad sin solución parcial | P6 |
| R-06 | El solver y el validador discrepan | Media | Alto | Validador independiente obligatorio y bucle de corrección | P2/P3 |
| R-07 | Determinismo imposible con límite de tiempo | Alta | Medio | Definir determinismo solo sin timeout; persistir resultados; marcar ejecuciones parciales | P3 |
| R-08 | Cambios de versión de OR-Tools alteran resultados/rendimiento | Media | Medio | Versión fijada, benchmarks y golden tests | P3 |
| R-09 | La IA de reconocimiento o valoración desborda el alcance | Alta | Alto | Aislada en P8, con go/no-go y sin dependencia del MVP | P8 |
| R-10 | Licencias no comerciales de datasets/modelos | Alta | Alto | Auditoría legal; fase experimental/no comercial; alternativas permisivas | P8 |
| R-11 | Privacidad de planos del hogar | Media | Alto | Procesamiento local, sin telemetría, API ligada a localhost | P4/P7 |
| R-12 | Presupuesto 0 insuficiente para GPU/CI/hosting | Media | Medio | CPU y ejecución local; CI gratuito; sin servicios obligatorios | P0/P8 |
| R-13 | Catálogo JSON impreciso o incompatible | Alta | Medio | Catálogo pequeño, genérico, versionado y editable; dimensiones por instancia; validación de esquema | P1/P7 |
| R-14 | Editor/visor SVG lento o difícil de usar | Media | Medio | Capas SVG y operaciones acotadas; medir con 50 muebles; alcance de editor cerrado a mobiliario | P5 |
| R-15 | Falta de diversidad real entre propuestas | Media | Medio | Umbral geométrico configurable, diagnóstico si no se alcanza y deduplicación | P3 |
| R-16 | DXF/PDF heterogéneo (unidades, bloques, capas) | Alta | Medio | Importador automático con validación y mapeo explícito; solo P8 | P8 |
| R-21 | El editor visual amplía el alcance y retrasa el MVP | Media | Alto | Alcance cerrado: solo mobiliario existente, sin muros/huecos; undo/redo acotado y render SVG reutilizado | P5 |
| R-22 | La restricción rectangular no cubre planos reales irregulares | Alta | Medio | Limitación explícita en UI/documentación; polígonos y paredes libres en fase posterior | P1/P5 |
| R-23 | La valoración IA futura es opaca o sesgada | Media | Alto | HITL, explicabilidad, métricas de acuerdo humano y prohibición de decisión automática | P8 |
| R-17 | Bus factor = 1 y scope creep | Alta | Alto | Fases cerradas, criterios de salida, ADRs y backlog priorizado | Todas |
| R-18 | Una alternativa válida pero estéticamente pobre | Alta | Bajo | Puntuación transparente con pesos fijos; el usuario decide | P3/P5 |
| R-19 | Aceptación concurrente sobre versión base obsoleta | Baja | Medio | Control optimista por hash/versión y respuesta 409 | P4 |
| R-20 | Timeout deja al usuario sin respuesta | Media | Medio | Devolver mejor solución parcial marcada y diagnóstico; cancelación asíncrona | P3/P4/P5 |
| R-24 | Los límites 10/50 resultan insuficientes para casos reales | Media | Medio | Límites configurables por instalación; medir y ajustar sin cambiar el modelo | P1/P7 |
| R-25 | Los pesos fijos 35/30/25/10 no reflejan preferencias del usuario | Media | Bajo | Documentar el scoring; perfiles personalizables solo en fase posterior | P3/P7 |
| R-26 | El umbral geométrico produce menos de 3 propuestas | Media | Medio | Umbral configurable, deduplicación y motivo explícito; no relajar geometría válida | P3 |

---

## 10. Criterios de aceptación del MVP

| ID | Criterio | Verificación |
|---|---|---|
| AC-01 | Un JSON canónico válido se importa y muestra; uno inválido devuelve errores con ruta de campo | Tests de importación + e2e |
| AC-02 | Se pueden seleccionar 1 o 2 habitaciones; la tercera se rechaza con mensaje claro | Test de UI |
| AC-03 | Los muebles bloqueados conservan pose y habitación exactas en todas las alternativas y no se desbloquean | Igualdad de pose + test |
| AC-04 | Paredes, huecos y polígonos de habitación no cambian durante la generación (hash idéntico) | Hash antes/después |
| AC-05 | Se generan hasta 3 propuestas distintas (3 por defecto) cuando existen; si no, menos con motivo explícito y nunca geometría inválida | Tests de solver + validador |
| AC-06 | Toda alternativa publicada pasa dimensiones, contención, no solape, clearances, acceso a puerta, pasillo mínimo y circulación | Validador independiente |
| AC-07 | Las propuestas son distintas si su desplazamiento geométrico medio supera el umbral configurable; si no, se devuelven menos con motivo | Test de diversidad |
| AC-08 | Cada propuesta puntúa 0–100 con componentes de circulación 35 %, espacio libre 30 %, funcionalidad 25 % y equilibrio visual 10 %, sumando 100 % | Test de scoring |
| AC-09 | Aceptar crea una versión hija de la base, conserva la anterior y rechaza bases obsoletas (409) | Test de integración |
| AC-10 | Plano de referencia (≤ 50 móviles): p95 ≤ 60 s, tope duro ≤ 120 s, timeout marcado como parcial | Benchmark |
| AC-11 | Determinismo: misma entrada, versión, semilla y sin timeout ⇒ salida idéntica | Golden test repetido |
| AC-12 | Caso infactible devuelve al menos una causa accionable | Tests de diagnóstico |
| AC-13 | Suite unitaria, integración y e2e verde; cobertura ≥ 80 % en núcleo | CI |
| AC-14 | Export JSON hace round-trip con hash idéntico | Test de exportación |
| AC-15 | No hay llamadas a APIs de pago; funciona offline tras construir imágenes; licencias auditadas | Revisión + test de red |
| AC-16 | La UI es usable con teclado en selección/comparación y cumple contraste AA | Auditoría + tests |
| AC-17 | Cancelar una generación detiene el job y libera recursos | Test de integración |
| AC-18 | El editor selecciona, mueve, rota, bloquea, edita medidas y aplica undo/redo sobre muebles; guarda una versión hija validada y nunca muta la anterior; muros, huecos y habitaciones son de solo lectura | Tests e2e + integración |
| AC-19 | Un plano con habitaciones no rectangulares o rotaciones distintas de 90° se rechaza en el MVP con error claro | Tests de validador |
| AC-20 | El prototipo arranca y funciona en local sin login ni sesión; la API no se expone fuera de localhost/compose | Test e2e + configuración |
| AC-21 | El editor y el solver reutilizan el mismo validador; una edición inválida no se puede guardar | Tests de integración |
| AC-22 | El catálogo JSON propio se carga y valida; las dimensiones por instancia pueden diferir de los defaults y se conservan al guardar | Tests de catálogo + e2e |
| AC-23 | Los límites por defecto 10/50 se aplican y son configurables; un plano de 11 habitaciones o 51 muebles se rechaza con `SCOPE_EXCEEDED` | Tests de integración + configuración |
| AC-24 | La generación es asíncrona: `POST` devuelve 202, el worker procesa el job y la UI hace polling; cancelar detiene el job | Tests de integración + e2e |
| AC-25 | Los umbrales ergonómicos provisionales se aplican por defecto, pueden sobrescribirse por configuración y un valor inválido se rechaza | Tests de configuración + validador |
| AC-26 | El umbral geométrico de diversidad es configurable: modificarlo cambia el conjunto de propuestas o el motivo de devolver menos de 3 | Tests de solver + configuración |

**Definición de terminado (DoD) por historia:** código revisado, tests, contrato actualizado, documentación/ADR si aplica, lint y tipos verdes, sin regresión de rendimiento y sin dependencias de pago.

---

## 11. Decisiones técnicas

### 11.1 Decisiones del MVP cerradas

| ID | Decisión | Estado |
|---|---|---|
| D-01 | Importación inicial JSON canónico + editor visual de mobiliario; DXF/PDF automáticos solo en P8 | Cerrada |
| D-02 | Solver independiente (librería pura) con Shapely + OR-Tools CP-SAT | Cerrada |
| D-03 | Rotaciones limitadas a 0/90/180/270 | Cerrada |
| D-04 | PostgreSQL + JSONB, sin PostGIS en el MVP | Cerrada |
| D-05 | Jobs asíncronos mediante worker + PostgreSQL | Cerrada |
| D-06 | Prototipo local de un usuario, sin autenticación | Cerrada |
| D-07 | Editor y visor en Angular con SVG | Cerrada |
| D-08 | Puntuación fija: circulación 35 %, espacio libre 30 %, funcionalidad 25 %, equilibrio visual 10 % | Cerrada |
| D-09 | Ergonomía configurable: pasillo 600 mm, puerta 800×800 mm, ventana 300 mm, tolerancias 10 mm/1 mm² (provisionales) | Cerrada |
| D-10 | Diversidad por desplazamiento medio de centros con umbral configurable, default 300 mm | Cerrada |
| D-11 | Persistencia normalizada + hash canónico; snapshot completo en alternativas | Cerrada |
| D-15 | Catálogo JSON propio de mobiliario genérico con dimensiones editables | Cerrada |
| D-16 | Límites configurables con defaults de 10 habitaciones y 50 muebles por plano | Cerrada |
| D-19 | Visión y valoración IA aisladas del núcleo; nunca sustituyen al validador | Cerrada |
| D-20 | Docker Compose local; sin hosting en el MVP | Cerrada |
| D-24 | Circulación: rejilla 50 mm, BFS de conectividad y comprobación geométrica de anchura con buffer negativo | Cerrada |
| D-26 | Editor SVG: seleccionar/mover/rotar/bloquear/editar medidas/undo-redo sobre muebles; muros, huecos y habitaciones no editables | Cerrada |

### 11.2 Decisiones pendientes

| ID | Decisión | Recomendación | Límite |
|---|---|---|---|
| D-12 | Tooling del monorepositorio | npm workspaces + `uv` para Python; scripts raíz; sin Nx inicialmente | P0 |
| D-13 | Testing frontend | Vitest + Playwright (en lugar de Karma/Jasmine) | P5 |
| D-14 | Estrategia IA/datasets | Fase experimental no comercial; auditar licencias antes de entrenar | P8 |
| D-17 | Formatos de export | JSON en MVP; PNG/PDF después | P6 |
| D-18 | Idiomas | Español primero; i18n desde P5 | P5 |
| D-21 | Typechecker Python | mypy o pyright; elegir uno y fijarlo | P0 |
| D-22 | Librería i18n Angular | `@angular/localize` vs. `ngx-translate` | P5 |
| D-23 | Migración de `schemaVersion` | Funciones puras encadenadas con tests | P1 |
| D-25 | Reintentos del worker | 2 reintentos solo para fallos transitorios | P4 |
| D-27 | Alcance de la valoración IA futura | Sugerir ranking/pesos con HITL; no decidir ni saltarse el validador | P8 |

**Bloqueantes:** no quedan decisiones de producto que bloqueen el MVP. D-14 y D-27 permanecen pendientes para P8; D-12, D-13, D-17, D-18, D-21, D-22, D-23 y D-25 son decisiones de implementación que se resuelven en su fase.

---

## 12. Hoja de ruta de importación automática e IA (futura)

### 12.1 Etapas

| Etapa | Entregable | Dependencia |
|---|---|---|
| A0 | Go/no-go, auditoría de licencias, ficha de dataset y alcance de valoración | P7 |
| A1 | Ingesta automática DXF/PDF y preproceso (deskew, escala, limpieza) | A0 |
| A2 | Segmentación de muros y habitaciones | A1 |
| A3 | Detección de puertas/ventanas | A2 |
| A4 | Detección y clasificación de muebles | A2 |
| A5 | Vectorización a JSON canónico + corrección humana | A2–A4 |
| A6 | Evaluación end-to-end e integración con el solver | A5 |
| A7 | Valoración de distribuciones: ranking/pesos aprendidos con HITL (opcional) | A6 |

### 12.2 Métricas objetivo (a validar)

- IoU de muros ≥ 0,85 en el conjunto de evaluación.
- F1 de habitaciones ≥ 0,85; F1 de huecos ≥ 0,80.
- mAP@0,5 de muebles ≥ 0,60.
- ≥ 95 % de planos válidos tras corrección humana.
- Tiempo de corrección < 5 min por plano.
- Acuerdo con el ranking humano ≥ 70 % en la valoración de distribuciones (métrica a definir en D-27).

### 12.3 Restricciones específicas

- Sin APIs de IA de pago; inferencia local en CPU (ONNX Runtime, cuantización).
- Entrenamiento solo con recursos gratuitos (p. ej., GPU de Kaggle/Colab con límites) o CPU en casos pequeños.
- Revisar licencias de CubiCasa5K, R2V, FloorPlanCAD y similares antes de cualquier uso; las licencias no comerciales condicionan el producto.
- La IA **propone**; el validador geométrico y el usuario **deciden**.
- La valoración IA es una sugerencia explicable; el ranking determinista y el usuario siguen siendo la referencia.
- Los planos son datos sensibles del hogar: consentimiento y procesamiento local.

---

## 13. Cronograma indicativo

| Tramo | Semanas | Hito |
|---|---|---|
| P0 | 1 | Base reproducible |
| P1 | 2 | Contrato y importación JSON |
| P2 | 2–3 | Validador geométrico |
| P3 | 4 | Alternativas válidas y deterministas |
| P4 | 2 | API, persistencia JSONB y jobs |
| P5 | 4 | Editor SVG y flujo completo en UI |
| P6 | 2 | Swap, export y pulido |
| P7 | 2 | MVP endurecido |
| Buffer | 2 | Imprevistos |
| **Total MVP** | **20–24** | Criterios AC-01…AC-26 |

> Estimaciones de una sola persona a tiempo completo. El rango alto refleja la incertidumbre del solver, del modo swap y del editor visual. P8 no está incluida.

---

## 14. Glosario

- **Pose**: centro, ancho, fondo y rotación de un mueble.
- **Plano canónico**: JSON versionado en mm que describe habitaciones, paredes, huecos y muebles.
- **Editor visual de mobiliario**: interfaz Angular/SVG para seleccionar, mover, rotar, bloquear, medir y deshacer/rehacer muebles; no edita la estructura.
- **Habitación rectangular**: rectángulo alineado a los ejes del plano, único tipo admitido en el MVP.
- **Catálogo JSON**: inventario propio y versionado de mobiliario genérico con dimensiones editables por instancia.
- **Diversidad geométrica**: desplazamiento medio de los muebles entre dos propuestas, comparado con un umbral configurable.
- **Puntuación**: 35 % circulación, 30 % espacio libre, 25 % funcionalidad y 10 % equilibrio visual.
- **Alternativa/propuesta**: resultado inmutable de redistribución, no aceptado todavía.
- **Versión de plano**: snapshot inmutable aceptado de un plano.
- **Área útil**: polígono de habitación menos el espesor de muro y obstáculos fijos.
- **Clearance**: espacio libre requerido delante/detrás/a los lados de un mueble.
- **Candidato**: pose concreta precomputada para un mueble.
- **Grafo de conflictos**: pares de candidatos de muebles distintos que no pueden coexistir.
- **Corte de diversidad**: restricción que obliga a una alternativa a diferir de las anteriores.
- **HITL**: human-in-the-loop; corrección humana de una salida automática.
- **OBB**: caja orientada (oriented bounding box).
- **Infactible**: no existe solución que cumpla todas las restricciones duras.

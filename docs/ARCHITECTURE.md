# LoColoco — Arquitectura

| Campo | Valor |
|---|---|
| Documento | `docs/ARCHITECTURE.md` |
| Versión | 0.3 — decisiones D-05, D-08, D-09, D-10, D-15, D-16 y D-26 cerradas |
| Fecha | 2026-10-26 |
| Estado | MVP cerrado; solo quedan pendientes de implementación y P8 |
| Alcance | Monorepositorio, dominio, datos, API, solver, editor, UI e infraestructura |
| Implementación | Ninguna. No se han instalado dependencias |

> Documento de diseño. Describe la arquitectura **objetivo** del MVP geométrico y la frontera con la futura importación automática (DXF/PDF) y la IA entrenada (reconocimiento de planos y valoración de distribuciones). No contiene código ejecutable. Las decisiones cerradas y las pendientes se recogen en los apartados 16 y 17.

---

## 1. Principios y atributos de calidad

### 1.1 Principios

1. **El dominio no depende de infraestructura.** Entidades, invariantes y contrato de plano viven en un paquete puro, reutilizable por API, worker y tests.
2. **Un único contrato canónico.** El JSON de plano en milímetros enteros es la frontera entre importación, editor, solver, persistencia, API y UI. Se genera a partir de modelos tipados.
3. **El solver es una librería pura e independiente.** Recibe plan + petición y devuelve alternativas; no conoce HTTP ni SQL. Así se puede testear, versionar y extraer como servicio.
4. **La validación es obligatoria e independiente del solver.** Toda propuesta y toda edición se revalidan con un validador geométrico distinto del modelo de optimización (dimensiones, colisiones y circulación).
5. **Versiones inmutables.** Los planos aceptados no se mutan; el editor y las alternativas crean versiones hijas. Las alternativas son propuestas persistidas.
6. **Determinismo por diseño.** Orden estable, aritmética entera en el modelo, una sola semilla y una sola versión de solver fijada.
7. **Local-first, sin autenticación y coste cero.** Prototipo de un usuario, API ligada a localhost, sin telemetría, sin servicios obligatorios, sin APIs de pago; todo se ejecuta en local con Docker.
8. **La IA está aislada.** La visión futura produce el JSON canónico y la valoración futura sugiere rankings o pesos; ninguna participa en la validación ni sustituye al solver.
9. **Explicabilidad primero.** Cada alternativa expone puntuación, movimientos y motivos; el usuario decide.
10. **Modularidad extraíble.** Monorepositorio modular; si el solver o la visión necesitan escala, se extraen como servicios sin reescribir el dominio.
11. **El editor no es una autoridad geométrica.** El editor SVG solo modifica mobiliario existente; el servidor valida y versiona, y nunca guarda geometría inválida ni cambios estructurales.
12. **La generación es asíncrona.** La API encola un job; un worker independiente resuelve y persiste. No hay ejecución del solver en el proceso HTTP.

### 1.2 Prioridad de atributos

| Prioridad | Atributo | Razón |
|---|---|---|
| 1 | Corrección geométrica | Una propuesta inválida destruye la confianza |
| 2 | Determinismo y reproducibilidad | Comparaciones y aceptación auditables |
| 3 | Explicabilidad | El usuario debe entender y elegir |
| 4 | Rendimiento percibido | Generación acotada y progreso visible |
| 5 | Privacidad y coste | Restricciones del proyecto |
| 6 | Extensibilidad (IA, 3D, catálogo) | Futuro sin rehacer el núcleo |

---

## 2. Contexto del sistema

LoColoco es una aplicación local de un solo usuario (MVP) que transforma un plano estructurado en alternativas de mobiliario.

```mermaid
flowchart LR
  U["Usuario"] -->|"Navegador"| WEB["Angular SPA"]
  WEB -->|"REST JSON"| API["FastAPI"]
  API --> DB[("PostgreSQL")]
  API --> JOBS["Tabla de jobs"]
  JOBS --> W["Worker"]
  W --> SOL["Solver<br/>OR-Tools + Shapely"]
  W --> DB
  API -. "futuro" .-> VIS["Visión y valoración<br/>PyTorch"]
  VIS -. "JSON canónico y sugerencias" .-> API
```

Actores y sistemas externos:

- **Usuario**: importa el plano estructurado, edita el mobiliario con el editor, selecciona habitaciones, bloquea muebles, compara y acepta.
- **Navegador**: única interfaz; renderiza y edita mobiliario con SVG, pero no es autoridad geométrica ni puede cambiar la estructura.
- **Sin terceros**: no hay APIs de IA, telemetría ni almacenamiento externo en el MVP.
- **Futuro**: un servicio local opcional de importación automática (DXF/PDF), reconocimiento y valoración; su salida es siempre revisable.

---

## 3. Vista de contenedores

| Contenedor | Tecnología | Responsabilidad | Estado MVP |
|---|---|---|---|
| `web` | Angular + TypeScript + SVG | Importación, editor de mobiliario, visor, selección, configuración, comparación, aceptación | Sí |
| `api` | FastAPI + Pydantic | Contrato REST, casos de uso, validación de entrada, versiones; no ejecuta solver | Sí |
| `worker` | Python | Ejecuta jobs asíncronos, invoca solver y valida | Sí |
| `db` | PostgreSQL 16 + JSONB | Planos, versiones, alternativas, jobs, catálogo; sin PostGIS | Sí |
| `solver` (librería) | OR-Tools CP-SAT + Shapely | Candidatos, optimización, scoring, diagnósticos; independiente | Sí (en proceso) |
| `vision` (futuro) | PyTorch / ONNX Runtime | DXF/PDF/imagen → JSON canónico y valoración sugerida | No |

```mermaid
flowchart TB
  subgraph Cliente
    WEB["web · Angular"]
  end
  subgraph Servidor local
    API["api · FastAPI"]
    WORKER["worker · Python"]
    DB[("db · PostgreSQL")]
    SOL["solver · librería pura"]
    GEO["geometry · Shapely"]
    DOM["domain · contrato y reglas"]
    PERS["persistence · SQLAlchemy"]
    IMP["importers · JSON"]
  end
  WEB -->|"/api/v1"| API
  API --> DOM
  API --> GEO
  API --> PERS
  API --> IMP
  API --> DB
  WORKER --> SOL
  WORKER --> GEO
  WORKER --> PERS
  WORKER --> DB
  SOL --> GEO
  GEO --> DOM
  PERS --> DOM
  IMP --> DOM
```

Decisiones de despliegue:

- Un único `docker compose up` levanta `db`, `api`, `worker` y `web`.
- API y worker comparten imagen/imagen base y código; difieren en el comando de arranque.
- La cola es una **tabla de jobs** con `FOR UPDATE SKIP LOCKED`; no se añade Redis en el MVP.
- El solver corre **en el proceso del worker** (con límite de tiempo y subproceso de seguridad), no en el proceso HTTP.
- El prototipo no tiene autenticación: la API se publica solo en localhost y en la red interna de Compose.
- PostgreSQL almacena geometría en JSONB; **no se usa PostGIS** en el MVP.

---

## 4. Monorepositorio

### 4.1 Estructura propuesta

```text
LoColoco/
├─ apps/
│  ├─ web/                          # Angular (standalone components)
│  ├─ api/                          # FastAPI, routers, composición
│  └─ worker/                       # bucle de jobs
├─ libs/
│  ├─ python/
│  │  ├─ locoloco_domain/          # entidades, valores, invariantes, errores
│  │  ├─ locoloco_geometry/        # Shapely, poses, colisiones, validador
│  │  ├─ locoloco_solver/         # candidatos, CP-SAT, scoring, propuestas
│  │  ├─ locoloco_importers/       # JSON canónico y catálogo JSON (DXF/PDF FUTURO)
│  │  ├─ locoloco_persistence/     # SQLAlchemy, repositorios, migraciones
│  │  └─ locoloco_vision/          # FUTURO: visión y valoración, aislado
│  └─ ts/
│     ├─ contracts/                 # tipos generados desde OpenAPI/JSON Schema
│     ├─ geometry-view/             # visor y primitivas SVG reutilizables
│     ├─ plan-editor/               # editor SVG de mobiliario (sin estructura)
│     └─ ui/                        # componentes compartidos
├─ data/
│  └─ catalog/
│     └─ furniture-catalog.json     # catálogo propio, versionado y editable
├─ contracts/
│  ├─ openapi.json                  # generado y versionado
│  ├─ plan.schema.json              # versionado
│  ├─ catalog.schema.json           # esquema del catálogo
│  └─ examples/                     # planos canónicos de ejemplo
├─ docs/
│  ├─ PLAN.md
│  ├─ ARCHITECTURE.md
│  └─ adr/                          # decisiones (a crear al implementar)
├─ infra/
│  ├─ docker/                       # Dockerfiles
│  └─ compose/                      # compose dev / prod-local
├─ scripts/                         # tareas raíz (PowerShell/bash)
├─ tests/
│  ├─ fixtures/                     # planos sintéticos
│  └─ e2e/                          # Playwright
├─ .github/workflows/
├─ pyproject.toml                   # workspace uv
├─ package.json                     # npm workspaces
└─ docker-compose.yml
```

### 4.2 Tooling

- **JavaScript/TypeScript**: npm workspaces (sin Nx inicialmente), Angular CLI, TypeScript estricto.
- **Python**: `uv` con un workspace de paquetes y un lock único.
- **Orquestación**: scripts raíz (`make`/`task`) y scripts PowerShell equivalentes para Windows.
- **Contratos**: Pydantic como fuente de verdad; OpenAPI y JSON Schema generados; cliente TS generado; CI comprueba deriva.
- **Formato/lint**: Ruff (Python), ESLint + Prettier (TS), mypy o pyright (decidir, ver D-21).
- **Contenedores**: Dockerfiles multi-stage, usuario no root, imágenes pinneadas.

---

## 5. Módulos y dependencias

### 5.1 Paquetes Python

| Paquete | Responsabilidad | Depende de |
|---|---|---|
| `locoloco_domain` | Entidades, IDs, poses, invariantes, errores, contrato canónico | stdlib (+ Pydantic para modelos) |
| `locoloco_geometry` | Polígonos, offsets, colisiones OBB, clearances, conectividad, validador | domain, Shapely |
| `locoloco_solver` | Candidatos, conflictos, CP-SAT, scoring fijo, diversidad geométrica, diagnósticos | domain, geometry, OR-Tools |
| `locoloco_importers` | Lectura/validación del plano JSON y del catálogo JSON; DXF/PDF en fase futura | domain |
| `locoloco_persistence` | Modelos SQLAlchemy, repositorios, migraciones, cola | domain, SQLAlchemy, Alembic |
| `apps/api` | Routers, casos de uso, DTOs HTTP, composición; no invoca el solver | domain, geometry, persistence, importers, FastAPI |
| `apps/worker` | Claim de jobs, ejecución, cancelación, persistencia de resultados | domain, solver, persistence |
| `locoloco_vision` | Futuro: DXF/PDF/imagen → JSON canónico y valoración sugerida | domain (solo contrato) |

**Reglas de importación** (verificadas en CI):

- `domain` no importa `geometry`, `solver`, `persistence`, `fastapi` ni `sqlalchemy`.
- `geometry` no importa `solver`, `persistence` ni HTTP.
- `solver` no importa `persistence`, `fastapi` ni HTTP; solo lo invoca el worker.
- `vision` no es importado por ningún paquete del núcleo.
- `apps/api` y `apps/worker` son los únicos composition roots; el solver no se importa desde la API.

### 5.2 Librerías TypeScript

| Librería | Responsabilidad | Depende de |
|---|---|---|
| `contracts` | Tipos y cliente generados desde OpenAPI | — |
| `geometry-view` | Render SVG por capas, zoom, hit-testing, medidas | Angular, contracts |
| `plan-editor` | Selección, movimiento, rotación 90°, bloqueo, medidas y undo/redo de muebles | Angular, contracts, geometry-view |
| `ui` | Botones, diálogos, tarjetas, estados vacíos | Angular |
| `apps/web` | Features y composición de la aplicación | contracts, geometry-view, plan-editor, ui |

Las librerías no importan `apps/web`. El cliente HTTP se genera; no se escriben DTOs a mano.

### 5.3 Flujo de contratos

```mermaid
flowchart LR
  PY["Modelos Pydantic<br/>domain"] --> JS["plan.schema.json"]
  PY --> OA["openapi.json"]
  OA --> TS["@locoloco/contracts"]
  TS --> WEB["Angular"]
  JS --> IMP["Importador JSON"]
  JS --> CI["Verificación de deriva"]
  OA --> CI
```

- Los artefactos generados se versionan en `contracts/`.
- La CI regenera y falla si hay diferencias.
- `schemaVersion` del plano y versión de API (`/api/v1`) evolucionan por separado.
- Migraciones de esquema de plano: funciones puras `v0.1 → v0.2`, con tests de fixtures.
- `data/catalog/furniture-catalog.json` se valida contra `contracts/catalog.schema.json` en CI y al arrancar; un `catalogVersion` incompatible bloquea la carga.

---

## 6. Modelo de dominio

### 6.1 Vocabulario

- **Plano**: contenedor lógico de versiones.
- **Versión de plano**: snapshot inmutable de habitaciones, paredes, huecos y muebles.
- **Habitación**: en el MVP, rectángulo alineado a los ejes que representa el suelo libre interior; tipo y altura de techo.
- **Pared**: segmento central con espesor y altura; contiene huecos.
- **Hueco**: puerta, ventana o paso, posicionado sobre una pared.
- **Mueble**: instancia con pose rectangular, dimensiones, altura, bloqueo y clearances.
- **Pose**: centro, ancho, fondo y rotación (0/90/180/270).
- **Catálogo**: JSON propio y versionado de mobiliario genérico; las dimensiones de cada instancia son editables.
- **Editor visual**: interfaz Angular/SVG que selecciona, mueve, rota, bloquea, mide y deshace/rehace muebles existentes; no edita la estructura.
- **Petición de redistribución**: versión base, 1–2 habitaciones, bloqueos adicionales y opciones.
- **Alternativa/propuesta**: resultado de nuevas poses para los muebles móviles.
- **Movimiento**: cambio de un mueble (pose y/o habitación) respecto de la base.

### 6.2 Sistema de coordenadas y unidades

| Aspecto | Decisión |
|---|---|
| Unidad | Milímetros enteros (`mm`) |
| Origen | Esquina superior izquierda del plano |
| Eje X | Derecha |
| Eje Y | Abajo |
| Rotación | Grados clockwise alrededor del centro, en `{0, 90, 180, 270}` |
| Áreas | `mm²` enteros derivados |
| Almacenamiento | Coordenadas y dimensiones enteras; cálculos internos con flotantes, salida cuantizada |
| Tolerancias | Configurables, por defecto 10 mm en pared y 1 mm² en solape |
| Canonicalización | Claves ordenadas, arrays ordenados por `id`, UTF-8 NFC, sin espacios, hash SHA-256 |

**Polígono de habitación**: representa el **suelo libre interior** (cara interna de los muros). Las paredes son geometría independiente (línea central + espesor) para renderizado y ubicación de huecos; no se usan para recortar el polígono. El importador valida que los muros no invadan el polígono más allá de la tolerancia.

**Pose de mueble**: `centerMm` en coordenadas del plano; `widthMm` a lo largo del eje local X; `depthMm` a lo largo del eje local Y; `rotationDeg` clockwise. El footprint es el rectángulo rotado alrededor del centro.

**Restricción del MVP**: aunque el esquema canónico mantiene el polígono para evolución futura, el importador y el validador del MVP solo aceptan **habitaciones rectangulares alineadas a los ejes**. Los muebles son rectángulos (ancho × fondo) y las rotaciones se limitan a `{0, 90, 180, 270}`. Los planos irregulares se rechazan con un error de validación hasta una fase posterior. El editor solo modifica **mobiliario existente** (pose, medidas, bloqueo); muros, huecos y habitaciones son de solo lectura y la estructura solo cambia importando un JSON nuevo. Los límites por defecto son **10 habitaciones y 50 muebles por plano**, configurables.

### 6.3 JSON canónico de plano (v0.1)

```json
{
  "schemaVersion": "0.1.0",
  "catalogVersion": "2026.10",
  "units": "mm",
  "coordinateSystem": {
    "origin": "top-left",
    "xAxis": "right",
    "yAxis": "down",
    "rotation": "clockwise"
  },
  "id": "pl_01",
  "name": "Piso ejemplo",
  "rooms": [
    {
      "id": "room_living",
      "name": "Salón",
      "type": "living_room",
      "polygonMm": [[0, 0], [4200, 0], [4200, 3600], [0, 3600]],
      "ceilingHeightMm": 2500
    },
    {
      "id": "room_bed",
      "name": "Dormitorio",
      "type": "bedroom",
      "polygonMm": [[4320, 0], [7920, 0], [7920, 3600], [4320, 3600]],
      "ceilingHeightMm": 2500
    }
  ],
  "walls": [
    {
      "id": "wall_living_north",
      "startMm": [0, 0],
      "endMm": [4200, 0],
      "thicknessMm": 120,
      "heightMm": 2500,
      "loadBearing": true,
      "openings": [
        {
          "id": "door_entry",
          "kind": "door",
          "offsetMm": 800,
          "widthMm": 900,
          "heightMm": 2100,
          "roomId": "room_living",
          "swing": { "hinge": "start", "side": "interior", "angleDeg": 90 }
        }
      ]
    },
    {
      "id": "wall_living_west",
      "startMm": [0, 0],
      "endMm": [0, 3600],
      "thicknessMm": 120,
      "heightMm": 2500,
      "loadBearing": false,
      "openings": [
        {
          "id": "window_living",
          "kind": "window",
          "offsetMm": 1200,
          "widthMm": 1400,
          "heightMm": 1300,
          "sillMm": 900,
          "roomId": "room_living"
        }
      ]
    }
  ],
  "furniture": [
    {
      "id": "f_sofa",
      "catalogId": "sofa_3p",
      "roomId": "room_living",
      "label": "Sofá",
      "pose": {
        "centerMm": [2100, 3150],
        "widthMm": 2200,
        "depthMm": 900,
        "rotationDeg": 0
      },
      "heightMm": 850,
      "locked": false,
      "clearanceMm": { "front": 600, "back": 0, "left": 100, "right": 100 },
      "groupKey": "living_seating",
      "tags": []
    },
    {
      "id": "f_bed",
      "catalogId": "bed_160",
      "roomId": "room_bed",
      "label": "Cama",
      "pose": {
        "centerMm": [6100, 1800],
        "widthMm": 1600,
        "depthMm": 2000,
        "rotationDeg": 0
      },
      "heightMm": 600,
      "locked": true,
      "clearanceMm": { "front": 600, "back": 0, "left": 500, "right": 500 },
      "groupKey": "bed_set",
      "tags": []
    }
  ],
  "metadata": {
    "source": "manual",
    "notes": "Plano sintético de ejemplo",
    "createdAt": "2026-10-26T10:00:00Z"
  }
}
```

Campos relevantes:

| Campo | Regla |
|---|---|
| `schemaVersion` | Semver del contrato; obligatorio |
| `catalogVersion` | Versión del catálogo referenciado |
| `rooms[].polygonMm` | Polígono simple, ≥ 3 vértices, área > 0; en el MVP debe ser un rectángulo alineado a ejes |
| `rooms[].ceilingHeightMm` | Entero > 0; valida altura de muebles |
| `walls[].offsetMm` de huecos | Distancia desde el inicio del segmento; `0 ≤ offset` y `offset + width ≤ longitud` |
| `openings[].roomId` | Habitación a la que da servicio; usada para zona de acceso |
| `openings[].swing` | Solo puertas; define bisagra y lado de apertura |
| `furniture[].pose` | Centro, dimensiones y rotación; footprint rectangular derivado; rotación en `{0,90,180,270}`; medidas editables por instancia |
| `furniture[].clearanceMm` | Direccional en eje local; se interpreta como hard/soft según catálogo/regla |
| `furniture[].locked` | Bloqueo persistente; la petición puede añadir bloqueos temporales |
| `furniture[].groupKey` | Agrupación funcional opcional (mesillas, comedor) |

**Catálogo JSON**: `data/catalog/furniture-catalog.json` es la fuente versionada de mobiliario genérico y valores por defecto. Se valida contra `contracts/catalog.schema.json`, se carga al arrancar y se materializa en `furniture_catalog` para consultas. Las dimensiones de la instancia pueden sobrescribir los defaults; el `catalogVersion` del plano debe ser compatible.

**Límites**: valores por defecto `maxRoomsPerPlan = 10` y `maxFurniturePerPlan = 50`, configurables por instalación. Son límites de plano, no del solver: la generación sigue limitada a 1–2 habitaciones seleccionadas.

**Hash de contenido**: SHA-256 sobre el JSON canónico **incluyendo** `metadata` canónica (`source`, `notes`, `createdAt`), con claves ordenadas, arrays ordenados por `id`, números enteros y sin espacios. Los metadatos operativos (`id` de BD, `version_no`, `parent_version_id`, `created_at`, `created_by`, `source_ref`, `note` de versión y el propio hash) no forman parte del JSON canónico ni del hash. El hash estructural para inmutabilidad excluye muebles y metadata canónica; solo cubre identidad, nombre, esquema, catálogo, unidades, coordenadas, habitaciones y muros.

### 6.4 Invariantes de dominio

| ID | Invariante | Aplicación |
|---|---|---|
| I-01 | Paredes, huecos y polígonos no cambian durante una alternativa ni desde el editor | Hash estructural de la versión |
| I-02 | Bloqueados conservan pose y habitación y no se desbloquean | Comparación exacta |
| I-03 | Mueble íntegro dentro de una habitación permitida | Validador |
| I-04 | Sin solapes por encima de tolerancia | Validador |
| I-05 | Zonas de puerta, pasillo mínimo y circulación | Validador |
| I-06 | Compatibilidad mueble–tipo de habitación | Catálogo + validador |
| I-07 | Toda alternativa publicada pasa el validador | Worker/API |
| I-08 | Versiones inmutables; aceptar o editar crea hija | Persistencia |
| I-09 | Rotación en múltiplos de 90° | Esquema + BD |
| I-10 | Medidas enteras en mm | Esquema |
| I-11 | Un mueble no puede pertenecer a dos habitaciones | Esquema/persistencia |
| I-12 | La altura del mueble no supera el techo | Validador |
| I-13 | `schemaVersion` compatible con el código | Importador |
| I-14 | Habitaciones rectangulares alineadas a ejes y muebles rectangulares en el MVP | Importador/validador |
| I-15 | El editor nunca muta una versión; guarda una hija validada | API/persistencia |
| I-16 | El editor solo modifica muebles existentes; estructura de solo lectura | Validador/API |
| I-17 | Límites por defecto 10 habitaciones/50 muebles, configurables | API/configuración |
| I-18 | Puntuación fija 35/30/25/10 que suma 100 % | Scoring |
| I-19 | Propuestas distintas por umbral geométrico configurable | Solver/validación |

---

## 7. Persistencia

### 7.1 Estrategia

- PostgreSQL 16, **sin PostGIS** (decisión cerrada del MVP): la geometría se calcula en Python con Shapely y se almacena en columnas `JSONB` de enteros. PostGIS solo se evaluará después del MVP si aparecen consultas espaciales del lado del servidor.
- IDs **UUIDv7** generados en aplicación (ordenables por tiempo).
- Timestamps `timestamptz` en UTC.
- Enums como `text` con `CHECK` (más portables que tipos nativos).
- Migraciones con Alembic.
- Tablas normalizadas como fuente de verdad; el JSON canónico se reconstruye de forma determinista. `plan_versions.metadata` conserva la metadata canónica del plano, separada de los campos operativos de la versión. Las alternativas guardan un **snapshot completo** para auditoría y aceptación sin recomputar.
- El **catálogo JSON** es la fuente versionada; `furniture_catalog` es una materialización para consultas y se valida al arrancar.
- Los límites de plano (`maxRoomsPerPlan=10`, `maxFurniturePerPlan=50`) y los umbrales ergonómicos/diversidad se leen de configuración de la instalación.
- Las claves primarias y foráneas son UUIDv7. Para preservar el round-trip del JSON canónico se añaden columnas `canonical_id` en `plans`, `rooms`, `walls`, `openings` y `furniture_instances`; el JSON exportado usa esos identificadores estables.

### 7.2 Modelo entidad-relación

```mermaid
erDiagram
  PROJECTS ||--o{ PLANS : contains
  PLANS ||--o{ PLAN_VERSIONS : versions
  PLAN_VERSIONS ||--o{ ROOMS : has
  PLAN_VERSIONS ||--o{ WALLS : has
  WALLS ||--o{ OPENINGS : has
  PLAN_VERSIONS ||--o{ FURNITURE_INSTANCES : has
  FURNITURE_CATALOG ||--o{ FURNITURE_INSTANCES : types
  ROOMS ||--o{ FURNITURE_INSTANCES : hosts
  PLAN_VERSIONS ||--o{ REDISTRIBUTIONS : base
  REDISTRIBUTIONS ||--o{ ALTERNATIVES : produces
  ALTERNATIVES ||--o{ ALTERNATIVE_MOVES : lists
  FURNITURE_INSTANCES ||--o{ ALTERNATIVE_MOVES : origin
  JOBS ||--o| REDISTRIBUTIONS : runs
```

### 7.3 Tablas

#### `projects`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid PK | UUIDv7 |
| `name` | text | Obligatorio |
| `description` | text | Opcional |
| `owner_id` | uuid null | Reservado para futuro multiusuario; sin uso en el prototipo sin auth |
| `created_at`, `updated_at` | timestamptz | UTC |

#### `plans`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid PK | |
| `project_id` | uuid FK | `ON DELETE CASCADE` |
| `name` | text | |
| `source_type` | text | `json`, `editor`, `manual`; `dxf`/`vision` solo en fase futura |
| `source_ref` | text null | Nombre/hash del archivo; nunca ruta del cliente |
| `created_at` | timestamptz | |

#### `plan_versions`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid PK | |
| `plan_id` | uuid FK | |
| `version_no` | int | `UNIQUE(plan_id, version_no)` |
| `parent_version_id` | uuid null FK | Autorreferencia |
| `schema_version` | text | |
| `catalog_version` | text | |
| `coordinate_system` | jsonb | |
| `content_hash` | char(64) | SHA-256 canónico |
| `created_at` | timestamptz | |
| `created_by` | text | `local` en MVP |
| `note` | text null | Metadato operativo de la versión |
| `metadata` | jsonb null | Metadata canónica del plano (`source`, `notes`, `createdAt`) |

Índices: `(plan_id, version_no)` único; `(plan_id, created_at DESC)`.

#### `rooms`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid PK | |
| `plan_version_id` | uuid FK | `ON DELETE CASCADE` |
| `name` | text | |
| `room_type` | text | `living_room`, `bedroom`, `kitchen`, `bathroom`, `office`, `dining`, `hallway`, `storage`, `other` |
| `polygon_mm` | jsonb | Array de `[x, y]` enteros |
| `area_mm2` | bigint | Derivado y validado |
| `centroid_mm` | jsonb | Derivado |
| `ceiling_height_mm` | int | |
| `ordinal` | int | Orden estable |

Índice: `(plan_version_id)`.

#### `walls`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid PK | |
| `plan_version_id` | uuid FK | |
| `start_x_mm`, `start_y_mm`, `end_x_mm`, `end_y_mm` | int | |
| `thickness_mm` | int | > 0 |
| `height_mm` | int | > 0 |
| `load_bearing` | boolean | |
| `ordinal` | int | Orden estable |

#### `openings`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid PK | |
| `wall_id` | uuid FK | `ON DELETE CASCADE` |
| `kind` | text | `door`, `window`, `passage` |
| `offset_mm` | int | Desde el inicio del muro |
| `width_mm`, `height_mm` | int | |
| `sill_mm` | int null | Ventanas |
| `room_id` | uuid null FK | Habitación servida |
| `swing` | jsonb null | Puertas |

#### `furniture_catalog`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid PK | |
| `code` | text | `UNIQUE`; referencia desde el plano |
| `name` | text | |
| `category` | text | Sofá, cama, armario, mesa… |
| `room_types` | text[] | Compatibilidad |
| `default_width_mm`, `default_depth_mm`, `default_height_mm` | int | |
| `wall_affinity` | text | `none`, `back`, `side` |
| `clearance` | jsonb | Defaults direccionales |
| `stackable` | boolean | |
| `metadata` | jsonb | Extensible |
| `catalog_version` | text | |

El catálogo se carga desde `data/catalog/furniture-catalog.json` (mobiliario genérico, propio y versionado) y se materializa en esta tabla. En el MVP solo contiene muebles de footprint rectangular. Los defaults del catálogo se editan en el JSON; el editor solo modifica las dimensiones de cada instancia (ancho, fondo y alto). No se depende de catálogos comerciales.

#### `furniture_instances`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid PK | |
| `plan_version_id` | uuid FK | |
| `room_id` | uuid FK | |
| `catalog_id` | uuid null FK | |
| `label` | text | |
| `center_x_mm`, `center_y_mm` | int | |
| `width_mm`, `depth_mm`, `height_mm` | int | |
| `rotation_deg` | int | `CHECK IN (0,90,180,270)` |
| `locked` | boolean | |
| `clearance` | jsonb | |
| `group_key` | text null | |
| `tags` | text[] | |
| `ordinal` | int | Orden estable |

Índices: `(plan_version_id)`, `(room_id)`, GIN en `tags` solo si se necesita búsqueda.

#### `redistributions`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid PK | |
| `plan_version_id` | uuid FK | Base inmutable |
| `mode` | text | `redistribute`, `swap` |
| `room_ids` | uuid[] | 1–2; `CHECK cardinality BETWEEN 1 AND 2` |
| `options` | jsonb | Alternativas, umbrales, semilla |
| `result_status` | text | `complete`, `partial`, `infeasible` |
| `error_code` | text null | |
| `error_detail` | jsonb null | Diagnóstico |
| `idempotency_key` | text null | Único si se usa |
| `created_at`, `started_at`, `finished_at` | timestamptz | |

Índice: `(plan_version_id, created_at DESC)`.

#### `jobs`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid PK | |
| `type` | text | `redistribution` |
| `ref_id` | uuid | Referencia a `redistributions` |
| `status` | text | `queued`, `running`, `succeeded`, `failed`, `cancelled` |
| `progress` | smallint | 0–100 por etapa |
| `attempts` | smallint | Máx. 2 |
| `available_at` | timestamptz | Backoff |
| `locked_at`, `locked_by` | timestamptz/text | Heartbeat |
| `last_error` | jsonb null | |
| `created_at`, `updated_at` | timestamptz | |

Índice parcial para la cola: `(available_at) WHERE status = 'queued'`.

#### `alternatives`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid PK | |
| `redistribution_id` | uuid FK | |
| `rank` | int | 1..N; `UNIQUE(redistribution_id, rank)` |
| `score` | numeric(5,1) | 0–100 |
| `score_breakdown` | jsonb | Componentes y pesos |
| `status` | text | `proposed`, `accepted`, `rejected` |
| `proposed_snapshot` | jsonb | Plano canónico completo propuesto |
| `validation_report` | jsonb | Resultado del validador independiente |
| `solver_stats` | jsonb | Tiempo, candidatos, conflictos, objetivo |
| `created_at` | timestamptz | |

#### `alternative_moves`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid PK | |
| `alternative_id` | uuid FK | |
| `furniture_instance_id` | uuid FK | |
| `move_type` | text | `stay`, `move`, `swap` |
| `from_room_id`, `to_room_id` | uuid | |
| `from_pose`, `to_pose` | jsonb | |
| `locked` | boolean | Snapshot del bloqueo |

### 7.4 Versionado y aceptación

1. Importar JSON crea `plan` + `plan_version` v1.
2. El editor guarda mediante `POST /plans/{planId}/versions` con `baseVersionId`; la API valida el JSON canónico completo, comprueba que la estructura es idéntica a la base y crea una versión hija si cambian muebles o metadata canónica. Si el contenido no cambia, responde con la versión existente sin duplicar.
3. Generar crea `redistribution` + `job`; no crea versión.
4. Cada `alternative` guarda snapshot propuesto, movimientos y validación.
5. Aceptar:
   - Verifica que la alternativa está `proposed` y que su versión base es la **cabeza actual** del plan; si no, `409`.
   - Revalida invariantes y bloqueos contra el snapshot.
   - Crea `plan_version` hija (`parent_version_id` = base) y actualiza la cabeza.
   - Marca la alternativa `accepted`; no muta la base.
6. Rama: aceptar dos alternativas distintas o guardar dos ediciones de la misma base genera versiones hijas; la UI muestra la cabeza y el historial.
7. Sin autenticación, `created_by` es `local`; no se aplican permisos por usuario.

### 7.5 Cola de trabajos

La generación es **siempre asíncrona**. La API solo valida, crea el job y devuelve `202`; el solver se ejecuta exclusivamente en el worker. No existe una ruta síncrona en la API.

- El worker reclama con:

  ```sql
  SELECT id FROM jobs
  WHERE status = 'queued' AND available_at <= now()
  ORDER BY created_at
  FOR UPDATE SKIP LOCKED
  LIMIT 1;
  ```

- Heartbeat cada 5 s; si se pierde, otro worker puede reclamar tras 30 s.
- Cancelación: el job pasa a `cancelled`; el worker aborta el subproceso del solver.
- Reintentos máximos: 2, solo para fallos transitorios; nunca para `INFEASIBLE`.
- El solver se ejecuta en un subproceso con tope duro de seguridad (p. ej., 150 s) además del límite interno de CP-SAT.
- La transición final (`job`, `redistribution`, `alternatives`) se hace en una transacción.

---

## 8. API REST

### 8.1 Convenciones

- Prefijo `/api/v1`.
- JSON en `camelCase`; fechas ISO 8601 UTC.
- IDs UUID en string.
- **Sin autenticación en el MVP**: un único usuario local; no hay login, sesión ni cabecera de autorización.
- Errores RFC 7807 (`application/problem+json`) con `code` estable y `details`.
- Paginación no necesaria en el MVP; listas acotadas.
- Idempotencia opcional en `POST /redistributions` y `POST /plans/{planId}/versions` mediante `Idempotency-Key`.
- `GET` de recursos inexistentes: `404`; validación: `422`; conflicto de versión: `409`; alcance excedido: `422` con código `SCOPE_EXCEEDED`.
- `options.alternatives` se valida en servidor en el rango `1..3`; por defecto 3.
- `options.profile` solo admite `balanced` en el MVP; no hay perfiles alternativos.
- `GET /meta` expone los límites efectivos (`maxRoomsPerPlan`, `maxFurniturePerPlan`), el umbral de diversidad y los pesos de scoring.
- Los errores de configuración (`CONFIG_INVALID`) y catálogo (`CATALOG_INVALID`) incluyen el campo o archivo afectado.

### 8.2 Endpoints

| Método | Ruta | Propósito | Respuesta |
|---|---|---|---|
| GET | `/health`, `/health/live` | Liveness | `200` |
| GET | `/ready`, `/health/ready` | Readiness (DB) | `200/503` |
| GET | `/meta` | Versión API, esquema, catálogo, límites, scoring y umbrales | `200` |
| POST | `/projects` | Crear proyecto | `201` |
| GET | `/projects` | Listar proyectos | `200` |
| GET | `/projects/{projectId}` | Detalle | `200` |
| POST | `/projects/{projectId}/plans/import` | Importar JSON canónico | `201` con plan/versión |
| POST | `/plans/{planId}/versions` | Guardar edición del editor como versión hija | `201` con versión |
| GET | `/plans/{planId}` | Plan y cabeza | `200` |
| GET | `/plans/{planId}/versions` | Historial | `200` |
| GET | `/plan-versions/{versionId}` | Versión canónica | `200` |
| POST | `/plan-versions/{versionId}/validate` | Validar sin generar | `200` con informe |
| GET | `/plan-versions/{versionId}/export` | Exportar JSON | `200` adjunto |
| POST | `/redistributions` | Crear generación | `202` con `jobId` |
| GET | `/redistributions/{id}` | Estado y opciones | `200` |
| GET | `/redistributions/{id}/alternatives` | Alternativas | `200` |
| POST | `/redistributions/{id}/cancel` | Cancelar | `202` |
| GET | `/alternatives/{id}` | Detalle y movimientos | `200` |
| POST | `/alternatives/{id}/accept` | Aceptar y versionar | `201` con versión |
| GET | `/furniture-catalog` | Catálogo y compatibilidades | `200` |

#### Guardado desde el editor

El editor mantiene el plano en memoria y lo envía completo al guardar. El servidor no confía en la geometría del cliente:

```json
{
  "baseVersionId": "018f...v1",
  "plan": { "...": "JSON canónico completo" },
  "note": "Ajuste de medidas del salón"
}
```

Reglas:

- Se valida esquema, rectángulos, rotaciones, bloqueos, medidas y coherencia estructural.
- Se compara el hash estructural con la base: muros, huecos, habitaciones, identidad y nombre deben ser idénticos; solo pueden cambiar muebles y metadata canónica.
- Se calcula el hash canónico, que incluye la metadata canónica; si coincide con la base, se devuelve la versión existente.
- Si cambió el mobiliario, se crea una versión hija y se actualiza la cabeza con control optimista.
- Un `baseVersionId` que no sea la cabeza actual devuelve `409`; el editor debe recargar.
- No hay guardado parcial ni borradores persistidos en el MVP.

### 8.3 Petición de generación

```json
{
  "planVersionId": "018f4c2a-7b1e-7c3a-9a10-5f3c2d1e0a11",
  "mode": "redistribute",
  "roomIds": ["018f...room_living", "018f...room_bed"],
  "lockedFurnitureIds": ["018f...f_bed"],
  "options": {
    "alternatives": 3,
    "profile": "balanced",
    "allowRotationDeg": [0, 90, 180, 270],
    "minAisleMm": 600,
    "doorClearanceMm": 800,
    "minDiversityMm": 300,
    "keepItemsInRoom": true,
    "preserveRoomFunction": true,
    "maxSolveSeconds": 90,
    "seed": 42
  }
}
```

Respuesta `202`:

```json
{
  "jobId": "018f4c2a-9d00-7a11-b222-0a1b2c3d4e5f",
  "redistributionId": "018f4c2a-9d00-7a11-b222-0a1b2c3d4e60",
  "status": "queued",
  "pollAfterMs": 1000
}
```

### 8.4 Alternativa

```json
{
  "id": "018f...alt1",
  "rank": 1,
  "score": 78.0,
  "scoreBreakdown": {
    "circulation": { "raw": 82.0, "weight": 0.35, "weighted": 28.7 },
    "freeSpace": { "raw": 76.0, "weight": 0.30, "weighted": 22.8 },
    "functionality": { "raw": 74.0, "weight": 0.25, "weighted": 18.5 },
    "visualBalance": { "raw": 80.0, "weight": 0.10, "weighted": 8.0 }
  },
  "moves": [
    {
      "furnitureId": "018f...f_sofa",
      "moveType": "move",
      "fromRoomId": "018f...room_living",
      "toRoomId": "018f...room_living",
      "fromPose": { "centerMm": [2100, 3150], "rotationDeg": 0 },
      "toPose": { "centerMm": [2100, 1350], "rotationDeg": 180 }
    }
  ],
  "validation": { "valid": true, "violations": [] },
  "proposedSnapshot": { "...": "plano canónico completo con la propuesta" },
  "solverStats": { "elapsedMs": 12400, "candidates": 412, "conflictPairs": 18320 }
}
```

### 8.5 Errores

```json
{
  "type": "about:blank",
  "title": "No se encontró una redistribución válida",
  "status": 422,
  "code": "INFEASIBLE",
  "detail": "Ningún candidato del armario cabe en el dormitorio con las puertas actuales.",
  "requestId": "req_01J...",
  "diagnostics": [
    {
      "code": "ITEM_NO_CANDIDATES",
      "furnitureId": "018f...f_wardrobe",
      "roomId": "018f...room_bed",
      "message": "Sin posiciones válidas: profundidad 600 mm y puerta a 300 mm.",
      "suggestions": ["Desbloquear la cama", "Aumentar el pasillo mínimo a 500 mm o reducir el armario"]
    }
  ]
}
```

Códigos estables previstos: `VALIDATION_ERROR`, `SCHEMA_UNSUPPORTED`, `CATALOG_INVALID`, `CONFIG_INVALID`, `NOT_FOUND`, `CONFLICT`, `SCOPE_EXCEEDED`, `INFEASIBLE`, `TIMEOUT`, `PARTIAL_RESULT`, `CANCELLED`, `INTERNAL`.

### 8.6 Ciclo de vida del job

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> running
  queued --> cancelled
  running --> succeeded
  running --> failed
  running --> cancelled
  succeeded --> [*]
  failed --> [*]
  cancelled --> [*]
```

`redistribution.result_status` distingue `complete`, `partial` (timeout con soluciones) e `infeasible` (sin solución y con diagnóstico), incluso cuando el job terminó en `succeeded` para el caso parcial.

La UI hace polling con backoff (1 s, 2 s, 3 s máx.) y detiene al terminar o al cancelar. SSE/WebSocket se pospone; no es necesario para el MVP.

---

## 9. Motor de redistribución (solver)

### 9.1 Pipeline

```text
solve(planVersion, request):
  1. Preparar: cuantizar, validar alcance, resolver catálogo,
     calcular áreas útiles, obstáculos fijos y zonas de puerta/ventana.
  2. Generar candidatos por mueble móvil (poses + rotaciones permitidas).
  3. Si un mueble móvil no tiene candidatos -> INFEASIBLE con diagnóstico.
  4. Construir grafo de conflictos entre candidatos de muebles distintos.
  5. Para cada alternativa 1..N:
       a. Construir CP-SAT con objetivo de puntuación fija y cortes de diversidad geométrica.
       b. Resolver con deadline parcial y una sola semilla/worker.
       c. Decodificar asignación -> poses propuestas.
       d. Validar con el validador independiente.
       e. Si es inválida: añadir corte explicativo y reintentar (máx. 2).
       f. Puntuar con el evaluador exacto, deduplicar y almacenar.
  6. Ordenar, recortar a N, devolver alternativas + estadísticas + diagnósticos.
```

El solver **no** escribe en base de datos ni conoce HTTP: es una **librería independiente** que solo importa dominio y geometría. El worker orquesta y persiste. En el MVP trabaja con habitaciones y muebles rectangulares y rotaciones de 90°; los bloqueados se tratan como restricciones duras y jamás se desbloquean automáticamente.

### 9.2 Candidatos

Para cada mueble móvil:

- Rotaciones permitidas: `0/90/180/270` (fijas en el MVP).
- Anclas:
  - Pose actual (referencia de desplazamiento cero).
  - Alineado a cada pared del cuarto, desplazándose en pasos de 100 mm.
  - Esquinas y centro del cuarto.
  - Cerca de su `groupKey` (mesilla junto a cama, silla junto a mesa).
  - Rejilla de respaldo cada 500 mm.
- Ajuste (snap) a 10 mm.
- Filtros duros:
  - Footprint dentro del polígono de la habitación.
  - Sin solape con obstáculos fijos (muebles bloqueados, sanitarios fijos, radiadores).
  - Sin invadir zonas de acceso de puerta.
  - Altura ≤ techo.
  - Compatibilidad de tipo de habitación (modo swap).
  - Afinidad de pared cuando el catálogo la exige (cabecero, armario).
- Poda:
  - Máximo ~80 candidatos por mueble.
  - Estratificación espacial + puntuación local para conservar diversidad.
  - Máximo ~4 000 candidatos totales; si se excede, se reduce por calidad.
  - Máximo 50 muebles por plano (default configurable); si se excede, `SCOPE_EXCEEDED`.

**Grafo de conflictos**:

- Broad phase por AABB y habitación; narrow phase OBB (SAT) para solapes.
- Un par de candidatos es conflictivo si sus footprints se solapan o si uno invade una zona dura del otro.
- Los muebles en habitaciones distintas no colisionan; en `swap`, el conflicto solo aplica dentro de la misma habitación asignada.
- Clearances obligatorias (catálogo/reglas) generan conflicto; las blandas van al objetivo.
- Pares conflictivos se materializan como bitsets para consultas rápidas.

### 9.3 Formulación CP-SAT

Conjuntos:

- `I`: muebles móviles.
- `C_i`: candidatos de `i`; cada candidato conoce su habitación.
- `P`: pares `((i,c),(j,d))` en conflicto.

Variables:

- `x[i,c] ∈ {0,1}`: el mueble `i` ocupa el candidato `c`.

Restricciones duras:

```text
(1) Para todo i: Σ_c x[i,c] = 1
(2) Para todo ((i,c),(j,d)) en P: x[i,c] + x[j,d] ≤ 1
(3) Bloqueados: no reciben candidatos y conservan su pose y habitación originales
(4) Modo redistribute: candidatos solo de la habitación original
(5) Modo swap: para cada mueble de A, candidatos solo de B; para cada mueble de B, candidatos solo de A.
    Además, AddBoolOr exige al menos un candidato de la habitación destino.
(6) Capacidad de área por habitación:
    Σ_i Σ_{c ∈ C_i, room(c)=r} area_i × x[i,c] ≤ area_útil_r − area_fija_r
(7) Diversidad geométrica (propuestas 2..N):
    Σ_i Σ_c d(i,c) × x[i,c] ≥ T × |I|
    donde d(i,c) = distancia euclídea del centro del mueble i en c
    respecto a su pose en la propuesta anterior, y T = minDiversityMm
(8) Altura, compatibilidad y zonas de puerta ya filtradas en candidatos
```

Objetivo (maximizar, coeficientes enteros):

```text
Σ_{i,c} s[i,c] × x[i,c]
```

`s[i,c]` es una aproximación lineal y local de los cuatro componentes de la puntuación (circulación, espacio libre, funcionalidad y equilibrio visual). El objetivo de CP-SAT es una **guía**; la puntuación publicada se calcula después con el evaluador exacto, incluyendo métricas globales (conectividad de circulación) que CP-SAT no modela directamente.

Parámetros:

- `num_search_workers = 1` y `random_seed` fijo.
- `max_time_in_seconds` por alternativa, derivado de un deadline global.
- Sin `log_search_progress` en producción; estadísticas agregadas.
- Versión de OR-Tools pinneada.

### 9.4 Puntuación fija

Puntuaciones por componente en `[0, 100]`; suma ponderada **fija**, sin perfiles alternativos en el MVP.

| Componente | Peso | Qué mide |
|---|---|---|
| Circulación | 0,35 | Pasillos, conectividad del espacio libre y acceso a puertas |
| Espacio libre | 0,30 | Área libre resultante, clearances y ocupación |
| Funcionalidad | 0,25 | Agrupación, ergonomía, compatibilidad y acceso a ventanas |
| Equilibrio visual | 0,10 | Alineación, simetría y reparto espacial |
| **Total** | **1,00** | |

Notas:

- Los pesos son fijos en el MVP; la API solo acepta `profile = "balanced"`.
- La puntuación final se redondea a un decimal y se acompaña del desglose y de las reglas blandas incumplidas.
- No hay componente separado de "coste de cambio"; la estabilidad se expresa solo mediante el umbral de diversidad entre propuestas.
- El desempate entre puntuaciones iguales es determinista por `id` de propuesta.

### 9.5 Propuestas y diversidad geométrica

- Se resuelve la primera propuesta con la puntuación fija.
- Para las siguientes, hasta un máximo de **3**:
  - **Diversidad geométrica**: `d(A,B) = (1/|I|) · Σ_i ||centro_i(A) − centro_i(B)||` en mm, sobre muebles móviles.
  - Umbral configurable `minDiversityMm` (default **300 mm**, debe ser > 0), validado en servidor; la rotación aislada no cuenta como diferencia.
  - Corte lineal en CP-SAT: `Σ_i Σ_c d(i,c) · x[i,c] ≥ minDiversityMm · |I|`.
  - Deadline repartido; nunca se supera el tope global.
- Si no se alcanza el número solicitado:
  - Se devuelven las propuestas válidas y distintas encontradas.
  - Se marca `partial` o `infeasible` con motivo (`NO_DIVERSE_SOLUTIONS`, `TIMEOUT`, `INFEASIBLE`).
- Deduplicación: dos propuestas con `d(A,B) < minDiversityMm` se consideran equivalentes; se conserva la mejor.
- El servidor rechaza `alternatives > 3`; no se generan más de tres ni se acepta un valor fuera de rango.

### 9.6 Validación posterior

- El validador independiente recalcula:
  - Hash estructural de paredes/habitaciones/huecos igual al de la base.
  - Bloqueados con pose y habitación idénticas.
  - Contención, solapes, alturas, compatibilidad y pertenencia a habitación.
  - Zonas de acceso de puerta y pasillo mínimo.
  - Conectividad del espacio libre.
- Si falla, se añade un corte específico (p. ej., prohibir esa asignación) y se reintenta; tras 2 intentos se descarta.
- Ninguna alternativa se persiste sin `validation_report.valid = true`.

### 9.7 Determinismo

- Orden canónico de muebles, candidatos y restricciones por `id`.
- Coeficientes y dimensiones enteras.
- Una semilla, un worker, versión pinneada.
- Sin llamadas a reloj o aleatoriedad no sembrada dentro del modelo.
- **Límite honesto**: con un límite de tiempo por reloj, la solución encontrada puede variar entre máquinas. Definición operativa:
  - Determinismo estricto en ejecuciones que terminan sin agotar el presupuesto (tests golden, `max_time` holgado).
  - En producción, toda ejecución con timeout se marca `partial` y **no** se promete reproducibilidad; se persiste el resultado para que la UI sea estable.
- Las alternativas aceptadas son inmutables; una regeneración puede diferir y eso es explícito.

### 9.8 Diagnóstico de infactibilidad

Antes y después de resolver:

1. Muebles con cero candidatos → causa concreta (dimensiones, puerta, compatibilidad).
2. Bloqueados que se solapan o invaden una zona dura → conflicto base.
3. Capacidad: área de muebles > área útil menos obstáculos → imposible.
4. Pasillo mínimo: calcular el máximo alcanzable por habitación.
5. Compatibilidad de tipos en `swap`.
6. Timeout sin solución → recomendar reducir alcance, desbloquear, aumentar tiempo o relajar un umbral (solo blandos).
7. Cada diagnóstico incluye `code`, entidad afectada y sugerencias accionables.

### 9.9 Modo `swap` (dos habitaciones)

- Los candidatos de cada mueble móvil se generan **solo en la habitación contraria**.
- `keepItemsInRoom = false`; `preserveRoomFunction = true` impide asignaciones incompatibles.
- Restricciones de capacidad por habitación (fórmula 6).
- Todo mueble no bloqueado de A debe terminar en B y todo mueble no bloqueado de B debe terminar en A.
- Los muebles bloqueados no reciben candidatos y permanecen en su habitación y pose originales.
- La habitación destino es una restricción dura, no una preferencia del scoring.
- La postcondición de cada alternativa vuelve a comprobar que el intercambio es completo.
- Los `groupKey` pueden separarse solo si el catálogo lo permite; por defecto se intenta mantener la agrupación.
- Si no hay una asignación completa, se devuelve `infeasible` con diagnóstico y **cero alternativas**. No se degrada a redistribución ni se publica un intercambio parcial.

### 9.10 Presupuesto de rendimiento

| Medida | Objetivo |
|---|---|
| Habitaciones por plano | ≤ 10 (default configurable) |
| Muebles por plano | ≤ 50 (default configurable) |
| Muebles móviles en alcance | ≤ 50 |
| Candidatos por mueble | ≤ 80 |
| Candidatos totales | ≤ 4 000 |
| Pares de conflicto | ≤ 2 000 000 (si se supera, poda adicional) |
| Tiempo por conjunto de 3 propuestas | p95 ≤ 60 s; tope 120 s |
| Memoria del worker | ≤ 1 GB para el alcance previsto |

Los límites de plano y el umbral de diversidad son configurables por instalación. Si se supera el alcance, la API responde `SCOPE_EXCEEDED` antes de resolver.

---

## 10. Validación geométrica

### 10.1 Catálogo de reglas (valores por defecto)

| ID | Regla | Tipo | Default | Configurable |
|---|---|---|---|---|
| R-GEOM-01 | Contención en habitación permitida | Dura | Footprint dentro del polígono; tolerancia 10 mm | Sí (tolerancia) |
| R-GEOM-02 | No solape entre muebles | Dura | Área de intersección > 1 mm² | Sí |
| R-GEOM-03 | Bloqueados sin cambios | Dura | Pose y habitación exactas | No |
| R-GEOM-04 | Paredes/habitaciones/huecos sin cambios | Dura | Hash estructural idéntico | No |
| R-GEOM-05 | Zona de acceso de puerta | Dura | 800 × 800 mm libre frente a la puerta (provisional) | Sí |
| R-GEOM-06 | Pasillo mínimo | Dura | 600 mm (provisional) | Sí |
| R-GEOM-07 | Altura de mueble | Dura | ≤ altura de techo | No |
| R-GEOM-08 | Compatibilidad de estancia | Dura | Catálogo `room_types` | Sí (catálogo) |
| R-GEOM-09 | Acceso a ventana | Blanda | Mueble ≤ antepecho si está a < 300 mm | Sí |
| R-GEOM-10 | Afinidad de pared | Blanda | Cabeceros/armarios junto a pared | Catálogo |
| R-GEOM-11 | Agrupación funcional | Blanda | Mesilla junto a cama, silla junto a mesa | Catálogo |
| R-GEOM-12 | Clearances direccionales | Blanda | Según catálogo/instancia (provisional) | Sí |
| R-GEOM-13 | Conectividad de circulación | Dura | Área libre conectada entre puerta y puntos de uso | Sí |
| R-GEOM-14 | Orientación de muebles | Blanda | Alineación a ejes del cuarto | Sí |
| R-GEOM-15 | Estancia no vacía de uso | Blanda | No dejar una habitación inutilizable | Sí |
| R-GEOM-16 | Habitación rectangular del MVP | Dura | Rectángulo alineado a ejes, área > 0 | No |
| R-GEOM-17 | Dimensiones válidas | Dura | Ancho/fondo/alto > 0; rotación en 90° | No |

Las reglas blandas penalizan la puntuación; las duras invalidan la propuesta. La separación se define por regla y es configurable, salvo las marcadas "No". La validación de **dimensiones, colisiones y circulación** es obligatoria: ninguna alternativa se publica ni el editor guarda sin superarla.

Los valores de clearances, pasillo, puerta, ventana y tolerancias son **provisionales y configurables** (settings de instalación y overrides validados por petición); no se presentan como estándar universal. La configuración inválida se rechaza con `CONFIG_INVALID` y el valor efectivo se expone en `/meta`. El umbral de diversidad `minDiversityMm` sigue la misma política.

### 10.2 Implementación

- Polígonos con Shapely (validación, intersección, buffer negativo, áreas).
- En el MVP, validación explícita de que cada habitación es un rectángulo alineado a ejes; las poses son rectángulos rotados en múltiplos de 90°.
- Poses con transformación afín; footprints como `Polygon` rotados.
- Contención: `room_polygon.buffer(-tolerance).contains(footprint)` con tolerancia de pared.
- Solape: `intersection.area > 1 mm²` (después de cuantizar; evita ruido flotante).
- Clearances: rectángulos direccionales en el marco local; se evalúan como blandas o duras según catálogo.
- Zona de puerta: rectángulo proyectado hacia el interior de la habitación servida, perpendicular al muro.
- Pasillo y conectividad: rejilla de ocupación a 50 mm, BFS de conectividad y comprobación geométrica de anchura erosionando el espacio libre con `buffer(-min_aisle_mm/2)`; un paso solo es válido si la componente erosionada conecta las zonas de puerta con el punto de uso. Las tolerancias del validador siguen siendo las documentadas. Determinista y acotada para el tamaño de plano previsto.
- Zonas de ventana: banda perpendicular de 300 mm; altura del mueble vs. antepecho.
- Todas las salidas incluyen violaciones con `ruleId`, severidad, entidades y medida.

### 10.3 Independencia

El validador:

- No importa `locoloco_solver`.
- Se usa en importación, generación, aceptación y exportación.
- Tiene su propia suite de fixtures válidos/inválidos.
- Se ejecuta siempre en el worker tras el solver y en la API al aceptar.

---

## 11. Frontend Angular

### 11.1 Estructura

```text
apps/web/src/app/
├─ core/
│  ├─ api/                # cliente generado, interceptores, errores
│  ├─ config/             # endpoints, features
│  └─ i18n/               # textos es/en
├─ shared/
│  ├─ ui/                 # botones, diálogos, tarjetas, estados
│  └─ pipes/
└─ features/
   ├─ plan-import/        # drag & drop, validación, errores
   ├─ plan-editor/        # edición SVG de mobiliario (sin muros ni huecos)
   ├─ plan-viewer/        # capas SVG, zoom, leyenda, medidas
   ├─ room-selection/     # selección 1–2 habitaciones
   ├─ constraints/        # bloqueos y opciones
   ├─ generation/         # creación, progreso, cancelación
   ├─ alternatives/       # tarjetas, puntuaciones, movimientos
   ├─ comparison/         # diff y overlay
   ├─ versions/           # historial y aceptación
   └─ catalog/            # consulta de compatibilidades
```

- Angular standalone components, `OnPush`, signals para estado local de feature.
- Sin NgRx inicialmente; servicios de feature con signals. Si la complejidad crece, se evalúa SignalStore.
- El cliente HTTP se genera desde `contracts`; no se escriben DTOs a mano.
- Lazy loading por ruta de feature.
- Sin lógica geométrica en el cliente: solo renderizado y medidas de presentación.

### 11.2 Visor

- SVG con capas (`rooms`, `walls`, `openings`, `furniture`, `overlays`).
- `viewBox` y transformaciones para pan/zoom; no se re-renderiza la geometría al hacer zoom.
- Muebles como `<g transform="translate(...) rotate(...)">` con rectángulos y etiquetas.
- Hit-testing por elementos SVG; selección de habitación y de mueble.
- Capas de depuración opcionales: zonas de puerta, clearances, cuadrícula.
- SVG es la decisión cerrada del MVP (D-07); no se introduce Canvas/Konva.
- Export de imagen/PDF no está en el MVP.

### 11.3 Flujo de usuario

1. Importar JSON (drag & drop o selector) o partir de un plano de ejemplo; mostrar errores por campo.
2. Ajustar el mobiliario con el editor SVG: seleccionar, mover, rotar, bloquear, editar medidas y undo/redo; guardar una versión hija validada. Muros, huecos y habitaciones no se editan.
3. Explorar el plano; seleccionar 1–2 habitaciones (la tercera se rechaza).
4. Bloquear/desbloquear muebles; elegir hasta 3 propuestas (3 por defecto) y ajustar el umbral de diversidad.
5. Generar; la API encola el job asíncrono y la UI muestra etapas (`preparando`, `resolviendo`, `validando`) y permite cancelar.
6. Comparar: pestañas o columnas, barras de puntuación (35/30/25/10), lista de movimientos, overlay base vs. propuesta.
7. Aceptar: confirmación, revalidación y creación de versión; refrescar historial.
8. Si infactible: mostrar diagnóstico y sugerencias; no dejar la UI en estado ambiguo.

### 11.4 Estado y errores

- Cada feature gestiona su estado; el `planVersionId` y la cabeza del plan son estado de sesión compartido.
- Polling con `RxJS` y cancelación al destruir la vista o al pulsar cancelar.
- Errores RFC 7807 mapeados a mensajes accionables; nunca mostrar trazas.
- Estados vacíos, de carga y de error explícitos.
- Accesibilidad: foco visible, navegación por teclado, etiquetas ARIA, contraste AA.
- i18n: español inicial; claves externas; inglés después.

### 11.5 Editor visual SVG

Alcance cerrado para el MVP:

- **Seleccionar** muebles existentes (y habitaciones solo como contexto/visualización).
- **Mover** muebles dentro del plano con snap/rejilla configurable.
- **Rotar** muebles en pasos de 90°.
- **Bloquear/desbloquear** muebles.
- **Editar medidas** de mobiliario: ancho, fondo y alto; las medidas de habitaciones, muros y huecos no son editables.
- **Deshacer/rehacer** acotado a la sesión del editor.
- **Guardar** como versión hija mediante `POST /plans/{planId}/versions`; nunca in-place.
- Validación en servidor antes de persistir; errores por entidad y campo.

Restricciones:

- **Muros, huecos y geometría de habitaciones son de solo lectura**; la estructura solo cambia importando un JSON canónico nuevo.
- No se añaden ni eliminan muebles en el MVP; solo se editan los existentes.
- No hay edición colaborativa ni bloqueo de documentos.
- El cliente no decide si una geometría es válida; solo muestra previsualizaciones.
- Los cambios del editor no se aplican a una propuesta ya generada: crean una versión base nueva.

---

## 12. Infraestructura y CI/CD

### 12.1 Docker Compose

| Servicio | Imagen/base | Puertos | Notas |
|---|---|---|---|
| `db` | `postgres:16-alpine` | interno 5432 | Volumen nombrado; healthcheck |
| `api` | Python slim + uv | 8000 | No root; depende de `db` healthy |
| `worker` | misma imagen que `api` | — | Comando worker; no root |
| `web` | Node build + nginx alpine | 8080 | Proxy `/api` a `api` |

- `docker-compose.yml` para desarrollo (bind mounts, recarga) y `compose.prod-local.yml` para imágenes construidas.
- `.env.example` versionado; `.env` ignorado.
- Sin secretos por defecto; credenciales locales de desarrollo.
- Límites de CPU/memoria para el worker en el perfil de producción local.
- Healthchecks y `depends_on` con condición.
- La generación es asíncrona: la API encola jobs en PostgreSQL y el worker los ejecuta; no hay Redis ni ejecución síncrona.
- Configuración por entorno: `LOCOLOCO_MAX_ROOMS=10`, `LOCOLOCO_MAX_FURNITURE=50`, `LOCOLOCO_MIN_DIVERSITY_MM=300` y valores ergonómicos provisionales.
- Sin Redis, sin servicios cloud.

### 12.2 Dockerfiles

- Multi-stage: dependencias → build → runtime mínimo.
- Python con `uv` y lock; usuario no root; `PYTHONDONTWRITEBYTECODE`.
- Angular build AOT; nginx con cabeceras de seguridad básicas.
- Imágenes pinneadas por digest en CI (documentado, no obligatorio en local).

### 12.3 CI (GitHub Actions)

Etapas:

1. Preparación de Python/uv y Node con caché.
2. Lint y formato (Ruff, ESLint, Prettier).
3. Typecheck (`mypy`/`pyright`, `tsc --noEmit`).
4. Tests unitarios y de propiedad.
5. Verificación de deriva de contratos (OpenAPI/JSON Schema/TS).
6. Tests de integración con PostgreSQL como servicio.
7. Build de imágenes Docker.
8. E2E Playwright (opcional en PR; obligatorio en `main`).
9. Escaneo de dependencias y auditoría de licencias.

Presupuesto 0: repositorio público con minutos gratuitos; si es privado, se ejecuta localmente con los mismos scripts. No se usan runners de pago ni GPU.

### 12.4 Entornos

- **Local**: Docker Compose, datos de ejemplo, sin autenticación.
- **CI**: contenedores efímeros, fixtures sintéticos.
- **Producción**: no definida en el MVP; el despliegue es local. Cualquier hosting futuro debe seguir siendo OSS/gratuito o financiado aparte.

---

## 13. Frontera de importación automática e IA (futura)

### 13.1 Contrato

El servicio de visión recibe una imagen/PDF (o un DXF) y devuelve el plan canónico con confianza. La valoración es un servicio separado o una extensión del mismo que recibe un plan y alternativas y devuelve sugerencias de ranking/pesos.

```json
{
  "plan": { "...": "JSON canónico v0.1" },
  "confidence": {
    "overall": 0.87,
    "walls": 0.91,
    "rooms": 0.88,
    "openings": 0.80,
    "furniture": 0.62
  },
  "warnings": [
    { "code": "LOW_FURNITURE_CONFIDENCE", "region": [120, 340, 480, 690] }
  ]
}
```

Contrato de valoración (opcional, futuro):

```json
{
  "planVersionId": "018f...v1",
  "alternatives": [{ "id": "018f...alt1", "features": { "circulation": 0.82 } }],
  "suggestedRanking": ["018f...alt1"],
  "suggestedWeights": { "circulation": 0.28, "functionality": 0.22 },
  "confidence": 0.71,
  "explanation": ["Mayor espacio libre frente a la puerta"]
}
```

- Nunca escribe directamente en la base de datos del núcleo.
- El resultado pasa por el importador/validador y por corrección humana antes de generar alternativas.
- La valoración sugerida no sustituye al scoring determinista ni al validador; el usuario decide.
- La API del núcleo no importa PyTorch; el servicio es un contenedor/paquete separado.

### 13.2 Pipeline previsto

1. Ingesta automática: DXF (parseo determinista) y PDF/imagen (rasterizado).
2. Preproceso: orientación, escala, ruido, detección de leyenda.
3. Segmentación de muros y habitaciones.
4. Detección de puertas/ventanas.
5. Detección y clasificación de muebles.
6. Vectorización y ensamblado al JSON canónico.
7. Puntuación de confianza y avisos.
8. UI de corrección humana (HITL) antes de usar el plano.
9. Valoración opcional de alternativas (ranking/pesos) con explicación.

### 13.3 Restricciones

- Sin APIs de pago; inferencia local CPU (ONNX Runtime, cuantización).
- Entrenamiento con recursos gratuitos o CPU; no se presupone GPU.
- Licencias de datasets y pesos revisadas antes de entrenar o distribuir.
- Privacidad: los planos no salen del equipo.
- La IA **no** sustituye al validador ni al solver; la valoración es una sugerencia explicable.
- DXF/PDF automáticos pertenecen a P8; el MVP no los acepta.

---

## 14. Seguridad, privacidad y observabilidad

### 14.1 Seguridad

| Riesgo | Mitigación |
|---|---|
| JSON malicioso o enorme | Límite de tamaño (p. ej., 5 MB), profundidad y esquema estricto (`extra=forbid`) |
| Catálogo JSON manipulados | Esquema estricto, límites de tamaño, validación de dimensiones y versión; nunca ejecuta código |
| Configuración inválida | Validación de rangos al arrancar y por petición; `CONFIG_INVALID` y valores efectivos en `/meta` |
| DXF/PDF malicioso (futuro P8) | Parseo aislado, límites, sin ejecución de scripts, deshabilitado por defecto |
| DoS por solver | Límites de alcance, deadlines, subproceso con kill, cuotas de jobs |
| Inyección SQL | ORM con parámetros; sin SQL dinámico |
| Acceso no autorizado | Prototipo sin auth por decisión explícita; bind a localhost/compose, sin exposición pública |
| CORS | Solo origen local de la UI |
| Dependencias comprometidas | Lockfiles, versiones pinneadas, escaneo, auditoría de licencias |
| Fuga de datos del hogar | Sin telemetría, logs sin geometría sensible, almacenamiento local |
| Contenedores | Usuario no root, imágenes mínimas, sin secretos embebidos |

- No se registran coordenadas completas ni nombres de muebles en logs por defecto; solo IDs y métricas.
- Backups locales documentados; cifrado en reposo fuera del MVP.

### 14.2 Privacidad

- Los planos son datos personales del hogar: se tratan como sensibles.
- Procesamiento 100 % local; no se envían a terceros.
- Exportación manual por el usuario.
- Sin analítica ni crash reporting externo.

### 14.3 Observabilidad

- Logs estructurados JSON con `requestId`, `jobId`, `redistributionId`, duración y código.
- Métricas del solver: candidatos, conflictos, tiempo por etapa, alternativas producidas, tasa de infactibilidad, rechazos del validador.
- Endpoint `/metrics` en formato Prometheus (opcional) o log agregado.
- Trazas no necesarias en el MVP.
- `health/live` y `health/ready`.

---

## 15. Estrategia de pruebas

| Nivel | Alcance | Herramientas previstas |
|---|---|---|
| Unidad | Dominio, poses, scoring, candidatos | pytest |
| Propiedad | Invariantes geométricas y de hash | Hypothesis |
| Golden | Solver determinista y fixtures conocidos | pytest + snapshots |
| Contrato | OpenAPI/JSON Schema y cliente TS | generadores + validadores |
| Integración | API + PostgreSQL + worker | pytest + contenedor |
| E2E | Flujo completo en navegador | Playwright |
| Rendimiento | Benchmarks de solver y API | pytest-benchmark / script |
| Seguridad | Entradas, límites, dependencias | tests + auditores |

Casos obligatorios:

- Mueble que no cabe en ninguna pose.
- Puerta bloqueada por un mueble bloqueado.
- Pasillo insuficiente.
- Dos habitaciones con intercambio imposible por compatibilidad.
- Bloqueados que ya se solapan en la base.
- Plano con 10 habitaciones y 50 muebles aceptado; 11 habitaciones o 51 muebles rechazados con `SCOPE_EXCEEDED`.
- Límites reducidos por configuración y reflejados en `/meta`.
- Timeout con y sin solución parcial.
- Aceptación concurrente (409).
- Round-trip de exportación con hash idéntico.
- Repetición determinista de una generación sin timeout.
- Editor selecciona, mueve, rota, bloquea, edita medidas y aplica undo/redo; guarda versión hija y conserva la base.
- Editor intenta modificar un muro, un hueco o la geometría de una habitación y no puede guardar.
- Guardado con `baseVersionId` obsoleto devuelve `409`.
- Catálogo JSON válido/ inválido, versión incompatible y medida de instancia distinta del default.
- Configuración ergonómica válida/ inválida y override de pasillo/puerta/clearances.
- Scoring: componentes 35/30/25/10, suma 1,00 y desglose reproducible.
- Diversidad geométrica: dos propuestas por encima/debajo de `minDiversityMm`; reducción a menos de 3 con motivo.
- Job asíncrono: 202, queued→running→succeeded, cancelación y reintento transitorio; ninguna ejecución de solver en la API.
- Flujo completo sin login ni cabecera de autorización.

---

## 16. Decisiones de arquitectura (ADR)

| ID | Decisión | Alternativas | Estado |
|---|---|---|---|
| ADR-001 | Monorepositorio modular con apps y libs | Polyrepo | Propuesto |
| ADR-002 | JSON canónico en mm enteros como contrato único | Base de datos como contrato; formatos por capa | Aceptado |
| ADR-003 | Versiones de plano inmutables; alternativas y editor crean hijas | Edición in-place | Aceptado |
| ADR-004 | Solver independiente: candidatos + CP-SAT con Shapely | NoOverlap2D continuo; heurísticas puras | Aceptado |
| ADR-005 | Rotaciones limitadas a 90° | Rotación libre | Aceptado |
| ADR-006 | Hasta 3 propuestas distintas por umbral geométrico configurable | Hamming; una sola solución; muestreo aleatorio | Aceptado |
| ADR-007 | PostgreSQL + JSONB, sin PostGIS en MVP | PostGIS desde el inicio | Aceptado |
| ADR-008 | Jobs asíncronos con worker + PostgreSQL y SKIP LOCKED | Redis + arq/Celery; ejecución síncrona | Aceptado |
| ADR-009 | Pydantic como fuente de verdad de contratos | OpenAPI-first escrito a mano | Propuesto |
| ADR-010 | Editor y visor SVG en Angular | Canvas/Konva | Aceptado |
| ADR-011 | Usuario único local sin autenticación en MVP | Cuentas desde el inicio | Aceptado |
| ADR-012 | Visión y valoración IA aisladas y fuera del MVP | IA integrada en el núcleo | Aceptado |
| ADR-013 | Docker Compose local como único despliegue MVP | Cloud gratuito | Aceptado |
| ADR-014 | Solo OSS y APIs gratuitas | Servicios de pago | Aceptado por restricción |
| ADR-015 | Validador geométrico obligatorio e independiente del solver | Confiar en el solver | Aceptado |
| ADR-016 | Persistencia normalizada + snapshot en alternativas | Snapshot completo en cada versión | Aceptado |
| ADR-017 | IDs UUIDv7 generados en aplicación | Secuenciales; UUIDv4 | Propuesto |
| ADR-018 | Editor SVG de mobiliario guarda versiones hijas validadas, nunca in-place | Borradores mutables; edición cliente | Aceptado |
| ADR-019 | MVP limitado a habitaciones y muebles rectangulares, 90° | Polígonos libres desde el inicio | Aceptado |
| ADR-020 | DXF/PDF automáticos solo en P8 | Importadores en el MVP | Aceptado |
| ADR-021 | Valoración IA como sugerencia con HITL | Decisión automática por modelo | Aceptado |
| ADR-022 | Catálogo JSON propio, genérico y versionado | Catálogo comercial; CSV sin esquema | Aceptado |
| ADR-023 | Límites 10 habitaciones/50 muebles configurables | Límites fijos; otro dimensionado | Aceptado |
| ADR-024 | Puntuación fija 35/30/25/10 sin perfiles | Perfiles configurables; pesos por petición | Aceptado |
| ADR-025 | Restricciones ergonómicas configurables con defaults provisionales | Valores fijos no configurables | Aceptado |
| ADR-026 | Diversidad geométrica por umbral configurable | Hamming; jitter de pesos | Aceptado |
| ADR-027 | Editor limitado a mobiliario; estructura de solo lectura | Editor de muros/huecos/estancias | Aceptado |

---

## 17. Decisiones técnicas

### 17.1 Decisiones cerradas del MVP

| ID | Decisión | Estado |
|---|---|---|
| D-01 | Importación inicial JSON + editor de mobiliario; DXF/PDF automáticos en P8 | Cerrada |
| D-02 | Solver independiente con Shapely + OR-Tools CP-SAT | Cerrada |
| D-03 | Rotaciones 0/90/180/270 | Cerrada |
| D-04 | PostgreSQL + JSONB, sin PostGIS en el MVP | Cerrada |
| D-05 | Jobs asíncronos worker + PostgreSQL | Cerrada |
| D-06 | Prototipo local sin autenticación | Cerrada |
| D-07 | Editor y visor Angular + SVG | Cerrada |
| D-08 | Puntuación fija 35 % circulación, 30 % espacio libre, 25 % funcionalidad, 10 % equilibrio visual | Cerrada |
| D-09 | Ergonomía configurable: pasillo 600 mm, puerta 800×800 mm, ventana 300 mm, tolerancias 10/1 (provisionales) | Cerrada |
| D-10 | Diversidad geométrica: desplazamiento medio de centros, umbral configurable, default 300 mm | Cerrada |
| D-11 | Persistencia normalizada + hash; snapshot en alternativas | Cerrada |
| D-15 | Catálogo JSON propio, genérico y editable | Cerrada |
| D-16 | Límites configurables 10 habitaciones/50 muebles | Cerrada |
| D-19 | Visión y valoración aisladas del núcleo | Cerrada |
| D-20 | Docker Compose local como despliegue del MVP | Cerrada |
| D-24 | Circulación: rejilla 50 mm, BFS de conectividad y comprobación geométrica de anchura con buffer negativo | Cerrada |
| D-26 | Editor de mobiliario: seleccionar/mover/rotar/bloquear/medir/undo-redo; muros y huecos no editables | Cerrada |

### 17.2 Decisiones pendientes

| ID | Decisión | Recomendación | Se resuelve en |
|---|---|---|---|
| D-12 | Tooling JS | npm workspaces (sin Nx) | P0 |
| D-13 | Testing frontend | Vitest + Playwright | P5 |
| D-14 | IA/datasets | Fase experimental no comercial; auditoría legal | P8 |
| D-17 | Export | JSON en MVP; PNG/PDF después | P6 |
| D-18 | Idiomas | Español; i18n desde P5 | P5 |
| D-21 | Typechecker Python | mypy o pyright (elegir uno y fijarlo) | P0 |
| D-22 | i18n Angular | `@angular/localize` vs. `ngx-translate` | P5 |
| D-23 | Estrategia de migración de `schemaVersion` | Funciones puras encadenadas con tests | P1 |
| D-25 | Política de reintentos del worker | 2 reintentos solo para fallos transitorios | P4 |
| D-27 | Alcance de la valoración IA futura | Ranking/pesos con HITL y explicación; nunca decisión automática | P8 |

**Bloqueantes:** no quedan decisiones de producto que bloqueen el MVP. D-14 y D-27 permanecen pendientes para P8; D-12, D-13, D-17, D-18, D-21, D-22, D-23 y D-25 son decisiones de implementación que se resuelven en su fase.

---

## 18. Glosario y referencias

### 18.1 Glosario

- **Alternativa**: propuesta de redistribución con snapshot y movimientos.
- **Candidato**: pose concreta precomputada para un mueble.
- **Clearance**: espacio libre requerido alrededor de un mueble.
- **Conflict graph**: pares de candidatos mutuamente excluyentes.
- **Editor visual**: interfaz SVG que edita mobiliario existente y guarda una versión hija validada; no modifica la estructura.
- **Diversidad geométrica**: desplazamiento medio de centros entre dos propuestas, comparado con `minDiversityMm`.
- **Valoración IA**: sugerencia futura de ranking/pesos; no sustituye al scoring ni al validador.
- **CP-SAT**: solver de programación por restricciones de OR-Tools.
- **HITL**: corrección humana en el bucle de la IA.
- **OBB**: caja orientada; footprint rotado de un mueble.
- **Pose**: centro, dimensiones y rotación de un mueble.
- **Snapshot**: JSON canónico completo de una propuesta.
- **Límites MVP**: defaults configurables de 10 habitaciones y 50 muebles por plano.
- **Timeout parcial**: ejecución que devuelve la mejor solución encontrada antes del límite.

### 18.2 Referencias previstas

- OR-Tools CP-SAT: documentación oficial de Google.
- Shapely: documentación de operaciones geométricas.
- Angular: guía de standalone components y signals.
- FastAPI: documentación de OpenAPI y Pydantic.
- PostgreSQL 16: documentación de JSONB e índices.
- RFC 7807: Problem Details for HTTP APIs.
- Modelo C4: contexto y contenedores.
- CubiCasa5K, R2V y FloorPlanCAD: verificar licencias antes de cualquier uso en P8.

---

## 19. Relación con el plan

- Requisitos, fases, riesgos y criterios de aceptación: `docs/PLAN.md`.
- Este documento define **cómo** se construye; el plan define **cuándo** y **con qué criterio de salida**.
- Toda decisión cerrada durante la implementación debe registrarse como ADR y actualizar la tabla del apartado 17.

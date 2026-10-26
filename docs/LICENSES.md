# Licencias previstas

P0 no incorpora código de terceros copiado. Las dependencias previstas son software libre con licencias permisivas:

| Componente | Licencia prevista |
|---|---|
| Angular | MIT |
| FastAPI | MIT |
| Uvicorn | BSD-3-Clause |
| Pydantic / pydantic-settings | MIT |
| SQLAlchemy | MIT |
| psycopg | LGPL-3.0 (uso como dependencia; revisar distribución) |
| PostgreSQL | PostgreSQL License |
| Ruff | MIT |
| mypy | MIT |
| Shapely | BSD-3-Clause |
| OR-Tools | Apache-2.0 |
| NumPy / pandas | BSD-3-Clause |
| protobuf | BSD-3-Clause |
| pytest / pytest-cov | MIT |
| ESLint | MIT |
| Prettier | MIT |
| Vitest | MIT |
| Docker images (Python, Node, nginx, PostgreSQL) | Licencias de sus distribuciones base |

P3 incorpora Shapely (BSD-3-Clause) y OR-Tools (Apache-2.0), ambas con licencias permisivas. Queda pendiente para P8 revisar datasets de planos y pesos de modelos antes de incorporarlos. No se usarán catálogos ni APIs de IA de pago.

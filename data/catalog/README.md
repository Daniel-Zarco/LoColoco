# Catálogo

`furniture-catalog.json` es el catálogo propio, genérico y versionado de mobiliario rectangular. Incluye dimensiones por defecto, tipos de habitación compatibles, afinidad de pared y clearances provisionales.

El catálogo se materializa en PostgreSQL al importar un plano o consultar `GET /api/v1/furniture-catalog`. Las dimensiones concretas de cada mueble pueden sobrescribirse en la instancia del plano sin modificar los defaults.

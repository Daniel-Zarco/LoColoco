from sqlalchemy.engine import make_url


class UnsafeTestDatabaseError(RuntimeError):
    pass


def validate_test_database_url(
    test_url: str | None,
    development_url: str | None = None,
) -> str:
    if not test_url:
        raise UnsafeTestDatabaseError("SPACEMIND_TEST_DATABASE_URL debe definirse explícitamente")

    try:
        url = make_url(test_url)
    except Exception as exc:
        raise UnsafeTestDatabaseError("SPACEMIND_TEST_DATABASE_URL no es una URL válida") from exc

    if not url.drivername.startswith("postgresql"):
        raise UnsafeTestDatabaseError("las pruebas destructivas solo se permiten sobre PostgreSQL")
    if url.host not in {"127.0.0.1", "localhost", "::1"}:
        raise UnsafeTestDatabaseError("la base de test debe estar en localhost")

    database = (url.database or "").strip().lower()
    if not database:
        raise UnsafeTestDatabaseError("la URL de test no indica base de datos")
    if not database.endswith("_test"):
        raise UnsafeTestDatabaseError("la base de test debe terminar en _test")
    if "prod" in database:
        raise UnsafeTestDatabaseError("la base de test parece apuntar a producción")
    if database in {"spacemind", "postgres", "template0", "template1"}:
        raise UnsafeTestDatabaseError("la base de test coincide con una base operativa conocida")

    if development_url:
        try:
            development = make_url(development_url)
        except Exception as exc:
            raise UnsafeTestDatabaseError(
                "SPACEMIND_DATABASE_URL no es una URL válida; abortando por seguridad"
            ) from exc
        development_database = (development.database or "").strip().lower()
        if development.host == url.host and development_database == database:
            raise UnsafeTestDatabaseError("la base de test coincide con la base de desarrollo")

    return test_url

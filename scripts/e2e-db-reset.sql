-- Reset seguro de la base de datos E2E aislada.
-- Se niega a ejecutarse sobre cualquier otra base o usuario.
DO $$
BEGIN
  IF current_database() <> 'locoloco_e2e_test' THEN
    RAISE EXCEPTION 'Reset bloqueado: base actual % (esperada locoloco_e2e_test)',
      current_database();
  END IF;
  IF current_user <> 'locoloco_e2e' THEN
    RAISE EXCEPTION 'Reset bloqueado: usuario actual % (esperado locoloco_e2e)',
      current_user;
  END IF;
END $$;

SET lock_timeout = '10s';

TRUNCATE TABLE
  alternative_moves,
  alternatives,
  jobs,
  redistributions,
  plan_versions,
  plans,
  projects,
  furniture_instances,
  openings,
  walls,
  rooms,
  furniture_catalog
RESTART IDENTITY CASCADE;

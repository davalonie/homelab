-- Ejecutar con psql -XAt y una cuenta con CONNECT en la base de la aplicación.
BEGIN READ ONLY;
SET LOCAL statement_timeout = '3s';
SELECT json_build_object(
    'sessions', numbackends,
    'commits', xact_commit,
    'rollbacks', xact_rollback,
    'deadlocks', deadlocks,
    'size_bytes', pg_database_size(datid)
)
FROM pg_stat_database
WHERE datname = current_database();
COMMIT;

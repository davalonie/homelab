-- Cuerpo propuesto para dbo.ResumenObservabilidad, sin DDL ni credenciales.
-- Evitar que la visibilidad limitada a la propia sesión parezca inactividad.
IF ISNULL(HAS_PERMS_BY_NAME(NULL, NULL, 'VIEW SERVER PERFORMANCE STATE'), 0) <> 1
    THROW 50001, 'Falta visibilidad de las DMV del servidor', 1;

SELECT
    COUNT_BIG(DISTINCT s.session_id) AS user_sessions,
    COUNT_BIG(r.request_id) AS requests,
    COUNT_BIG(CASE WHEN r.blocking_session_id > 0 THEN 1 END) AS blocked_requests,
    COUNT_BIG(CASE WHEN r.total_elapsed_time >= 5000 THEN 1 END) AS long_requests,
    (SELECT (ms_ticks - sqlserver_start_time_ms_ticks) / 1000
     FROM sys.dm_os_sys_info) AS uptime_seconds
FROM sys.dm_exec_sessions AS s
LEFT JOIN sys.dm_exec_requests AS r ON s.session_id = r.session_id
WHERE s.is_user_process = 1 AND s.session_id <> @@SPID;

-- Cuerpo de dbo.RecursosObservabilidad en la base que se desea medir.
-- Firmar este procedimiento y el de actividad por separado.
IF ISNULL(HAS_PERMS_BY_NAME(NULL, NULL, 'VIEW SERVER PERFORMANCE STATE'), 0) <> 1
    THROW 50001, 'Falta visibilidad de las DMV del servidor', 1;

SELECT
    (SELECT COUNT_BIG(*)
     FROM sys.dm_exec_connections AS c
     INNER JOIN sys.dm_exec_sessions AS s ON c.session_id = s.session_id
     WHERE c.parent_connection_id IS NULL AND s.is_user_process = 1
       AND c.session_id <> @@SPID) AS connections,
    (SELECT SUM(CAST(size AS bigint)) * 8192
     FROM sys.database_files WHERE type = 0) AS data_bytes,
    (SELECT SUM(allocated_extent_page_count) * 8192
     FROM tempdb.sys.dm_db_file_space_usage) AS tempdb_used_bytes,
    l.total_log_size_in_bytes AS log_bytes,
    l.used_log_space_in_bytes AS log_used_bytes,
    io.reads_total, io.writes_total,
    io.read_stall_seconds_total, io.write_stall_seconds_total
FROM sys.dm_db_log_space_usage AS l
CROSS JOIN (
    SELECT SUM(num_of_reads) AS reads_total,
           SUM(num_of_writes) AS writes_total,
           SUM(io_stall_read_ms) / 1000.0 AS read_stall_seconds_total,
           SUM(io_stall_write_ms) / 1000.0 AS write_stall_seconds_total
    FROM sys.dm_io_virtual_file_stats(DB_ID(), NULL)
) AS io;

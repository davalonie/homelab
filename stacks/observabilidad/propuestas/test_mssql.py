"""Simula la proyección y las uniones con datos ficticios. No ejecuta SQL Server."""
from contextlib import closing
from pathlib import Path
import sqlite3
import unittest


class Solicitudes(unittest.TestCase):
    def prueba(self, solicitudes):
        origen = Path(__file__).with_name("mssql.sql").read_text()
        # SQLite carece del permiso de servidor, @@SPID y COUNT_BIG.
        sql = origen[origen.index("SELECT"):].replace("@@SPID", ":sesion").replace("COUNT_BIG", "COUNT")
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                ATTACH ':memory:' AS sys;
                CREATE TABLE sys.dm_os_sys_info (ms_ticks, sqlserver_start_time_ms_ticks);
                CREATE TABLE sys.dm_exec_sessions (session_id, is_user_process);
                CREATE TABLE sys.dm_exec_requests
                  (session_id, request_id, blocking_session_id, total_elapsed_time);
                INSERT INTO sys.dm_os_sys_info VALUES (451000, 1000);
                INSERT INTO sys.dm_exec_sessions VALUES (1, 0), (2, 1), (3, 1), (4, 1);
            """)
            db.executemany("INSERT INTO sys.dm_exec_requests VALUES (?, ?, ?, ?)", solicitudes)
            return db.execute(sql, {"sesion": 2}).fetchall()

    def test_sin_solicitudes(self):
        self.assertEqual(self.prueba([]), [(2, 0, 0, 0, 450)])

    def test_exclusiones_y_varias_solicitudes(self):
        # Excluir sistema y monitor. Un bloqueador negativo no identifica otra sesión.
        filas = [(1, 0, 4, 9000), (2, 0, 4, 9000), (3, 0, 4, 5000),
                 (3, 1, -5, 4999), (4, 0, None, 70)]
        self.assertEqual(self.prueba(filas), [(2, 3, 1, 1, 450)])


class Recursos(unittest.TestCase):
    def test_recursos(self):
        origen = Path(__file__).with_name("mssql-recursos.sql").read_text()
        sql = origen[origen.index("SELECT"):].replace("@@SPID", ":sesion").replace("COUNT_BIG", "COUNT")
        sql = sql.replace("tempdb.sys.", "sys.").replace("virtual_file_stats(DB_ID(), NULL)", "virtual_file_stats")
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                ATTACH ':memory:' AS sys;
                CREATE TABLE sys.dm_exec_connections (session_id, parent_connection_id);
                CREATE TABLE sys.dm_exec_sessions (session_id, is_user_process);
                INSERT INTO sys.dm_exec_sessions VALUES (1, 0), (2, 1), (3, 1);
                INSERT INTO sys.dm_exec_connections VALUES (1, NULL), (2, NULL), (3, NULL), (3, 1);
                CREATE TABLE sys.database_files (size, type);
                INSERT INTO sys.database_files VALUES (1024, 0), (512, 0), (256, 1);
                CREATE TABLE sys.dm_db_file_space_usage (allocated_extent_page_count);
                INSERT INTO sys.dm_db_file_space_usage VALUES (64), (128);
                CREATE TABLE sys.dm_db_log_space_usage (total_log_size_in_bytes, used_log_space_in_bytes);
                INSERT INTO sys.dm_db_log_space_usage VALUES (2097152, 131072);
                CREATE TABLE sys.dm_io_virtual_file_stats
                  (num_of_reads, num_of_writes, io_stall_read_ms, io_stall_write_ms);
                INSERT INTO sys.dm_io_virtual_file_stats VALUES (10, 4, 10, 18), (5, 1, 25, 2);
            """)
            self.assertEqual(db.execute(sql, {"sesion": 2}).fetchall(),
                             [(1, 1536 * 8192, 192 * 8192, 2097152, 131072, 15, 5, 0.035, 0.020)])


if __name__ == "__main__":
    unittest.main()

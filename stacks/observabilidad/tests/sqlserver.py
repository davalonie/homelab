"""Ensayo desechable de SQL Server Developer. Solo Docker local, sin red ni volúmenes del host."""

import os
import re
import secrets
import subprocess as sp
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "propuestas"
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE.parent / "colectores"))
from ensayo_mssql import alta, baja, ensayo
from sql_canal import parse, render
from sql_local import read

IMAGE = next(
    line.split()[1]
    for line in (BASE.parents[1] / "sqlserver" / "compose.yaml").read_text().splitlines()
    if line.strip().startswith("image:")
)
DOCKER = ["docker", "--host=unix:///var/run/docker.sock"]


def password():
    return "aZ9_" + secrets.token_hex(24)


def run(*args, data="", env=None, check=True, timeout=30):
    return sp.run(
        [*DOCKER, *args], input=data, text=True, capture_output=True, env=env, timeout=timeout, check=check
    )


def test(cid, admin, binary):
    reader, key = password(), password()

    def sql(statement, user="sa", db="monitor", error=None):
        p = run(
            "exec",
            "-i",
            "-e",
            "SQLCMDPASSWORD",
            cid,
            "/opt/mssql-tools18/bin/sqlcmd",
            "-C",
            "-S",
            "tcp:127.0.0.1,1433",
            "-b",
            "-l",
            "1",
            "-t",
            "20",
            "-U",
            user,
            "-d",
            db,
            "-h",
            "-1",
            "-W",
            "-s",
            "|",
            env=dict(os.environ, SQLCMDPASSWORD=admin if user == "sa" else reader),
            data="SET NOCOUNT ON;\nGO\n" + statement + "\nGO\n",
            check=False,
        )
        out = (p.stdout + p.stderr).strip()
        if error is not None:
            assert p.returncode and error in out, "Se esperaba denegación " + error
        elif p.returncode:
            for s in (admin, reader, key):
                out = out.replace(s, "***")
            if "BEGIN TRANSACTION" in statement:
                out = re.sub(r"Az9_[a-f0-9]{48}", "***", out)
            raise RuntimeError(out[:450])
        return out

    for i in range(20):
        try:
            print("SQL Server", sql("SELECT SERVERPROPERTY('ProductVersion')", db="master"))
            break
        except RuntimeError:
            if i == 19:
                raise
            time.sleep(1)
    sql("CREATE DATABASE monitor COLLATE Modern_Spanish_CI_AS", db="master")
    sql("ALTER DATABASE monitor SET COMPATIBILITY_LEVEL = 160", db="master")
    trial = sql(ensayo()).splitlines()
    assert trial[-1] == "Revertido" and [len(row.split("|")) for row in trial[:-1]] == [5, 9]
    print("Ensayo transaccional revertido")
    suffix = secrets.token_hex(8)
    credential = "Az9_" + secrets.token_hex(24)
    assert sql(alta(suffix, credential)).splitlines()[-1] == "Instalado"
    local = parse(read(cid, suffix, credential))
    assert len(local) == 14 and local["user_sessions"] == 0 and local["data_bytes"] > 0
    assert len(render(local, 1).splitlines()) == 30
    sql(baja(secrets.token_hex(8)), error="51002")
    assert len(parse(read(cid, suffix, credential))) == 14
    assert sql(baja(suffix)).splitlines()[-1] == "Retirado"
    assert sql("SELECT COUNT(*) FROM sys.server_principals WHERE RIGHT(name,16)='" + suffix + "'") == "0"
    print("Alta, lectura local y retirada comprobadas")
    sql(f"""CREATE TABLE dbo.prueba (id int PRIMARY KEY, n int);
    INSERT dbo.prueba VALUES (1,0);
    CREATE LOGIN lector WITH PASSWORD='{reader}', DEFAULT_DATABASE=monitor;
    CREATE USER lector FOR LOGIN lector;
    CREATE CERTIFICATE FirmaDMV ENCRYPTION BY PASSWORD='{key}' WITH SUBJECT='Lectura agregada';
    DECLARE @cert varchar(max)=CONVERT(varchar(max),CERTENCODED(CERT_ID('FirmaDMV')),1);
    EXEC ('USE master; CREATE CERTIFICATE FirmaDMV FROM BINARY = '+@cert);
    USE master;
    CREATE LOGIN PermisoDMV FROM CERTIFICATE FirmaDMV;
    GRANT VIEW SERVER PERFORMANCE STATE TO PermisoDMV;""")
    for name, file in (
        ("ResumenObservabilidad", "mssql.sql"),
        ("RecursosObservabilidad", "mssql-recursos.sql"),
    ):
        sql(f"CREATE PROCEDURE dbo.{name} AS BEGIN SET NOCOUNT ON;\n{(BASE / file).read_text()}\nEND")
        sql(f"GRANT EXECUTE ON OBJECT::dbo.{name} TO lector")
        sql(f"EXEC dbo.{name}", "lector", error="50001")
        sql(f"ADD SIGNATURE TO OBJECT::dbo.{name} BY CERTIFICATE FirmaDMV WITH PASSWORD='{key}'")
        print(name, sql(f"EXEC dbo.{name}", "lector"))
    sql("ALTER CERTIFICATE FirmaDMV REMOVE PRIVATE KEY")
    sql("SELECT * FROM dbo.prueba", "lector", error="229")
    assert sql("SELECT HAS_PERMS_BY_NAME(NULL,NULL,'VIEW SERVER PERFORMANCE STATE')", "lector") == "0"
    run("cp", str(binary), cid + ":/tmp/sql_exporter")
    config = (
        (BASE / "sql-exporter.yaml")
        .read_text()
        .replace("sql.example.invalid", f"lector:{reader}@127.0.0.1")
        .replace("TrustServerCertificate=false", "TrustServerCertificate=true")
    )
    run("exec", "-i", cid, "sh", "-ec", "umask 077; cat >/tmp/exporter.yml", data=config)
    run(
        "exec",
        "-d",
        cid,
        "/tmp/sql_exporter",
        "-config.file=/tmp/exporter.yml",
        "-web.listen-address=127.0.0.1:9399",
    )

    def scrape():
        response = run(
            "exec",
            cid,
            "bash",
            "-ec",
            r"""exec 3<>/dev/tcp/127.0.0.1/9399
printf 'GET /metrics HTTP/1.0\r\nHost: localhost\r\n\r\n' >&3
cat <&3""",
            timeout=10,
        ).stdout
        lines = [s for s in response.splitlines() if s.startswith("homelab_mssql_")]
        assert response.startswith("HTTP/1.0 200 ")
        assert len({line.split()[0] for line in lines}) == len(lines)
        print(response.splitlines()[0], len(lines))
        return {k: float(v) for k, v in (s.split() for s in lines)}

    time.sleep(1)
    values = scrape()
    assert set(values) == set(re.findall("metric_name: (\\w+)", config))

    def metric(name):
        return values["homelab_mssql_" + name]

    assert metric("data_bytes") == int(
        sql("SELECT SUM(CAST(size AS bigint))*8192 FROM sys.database_files WHERE type=0")
    )
    assert metric("log_bytes") >= metric("log_used_bytes") > 0 and metric("tempdb_used_bytes") > 0
    assert metric("requests") == metric("user_sessions") == metric("connections") == 0
    with ThreadPoolExecutor(2) as pool:
        lock = pool.submit(sql, "BEGIN TRAN; UPDATE dbo.prueba SET n=1; WAITFOR DELAY '00:00:15'; ROLLBACK")
        for _ in range(25):
            if sql("SELECT n FROM dbo.prueba WITH (NOLOCK)") == "1":
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("No se obtuvo el bloqueo")
        wait = pool.submit(sql, "UPDATE dbo.prueba SET n=2")
        time.sleep(6)
        values = scrape()
        assert metric("blocked_requests") == 1 and metric("long_requests") == 2
        assert metric("requests") == metric("user_sessions") == metric("connections") == 2
        assert sql("SELECT COUNT(*) FROM sys.dm_exec_requests WHERE session_id<>@@SPID", "lector") == "0"
        print("Dos peticiones largas, una bloqueada. El lector directo no ve las demás peticiones.")
        lock.result()
        wait.result()
    values = scrape()
    assert metric("blocked_requests") == metric("long_requests") == metric("requests") == 0
    print(
        run("exec", cid, "sh", "-c", "ps -C sql_exporter -o rss=,time=").stdout.strip(), "KiB y CPU acumulada"
    )
    sql("DROP SIGNATURE FROM OBJECT::dbo.ResumenObservabilidad BY CERTIFICATE FirmaDMV")
    partial = scrape()
    assert set(values) - set(partial) == {
        "homelab_mssql_" + key
        for key in ("user_sessions", "requests", "blocked_requests", "long_requests", "uptime_seconds")
    }
    assert len(partial) == 9
    sql("REVOKE VIEW SERVER PERFORMANCE STATE FROM PermisoDMV", db="master")
    assert not scrape()


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        sys.exit("Uso: python3 tests/sqlserver.py /ruta/sql_exporter")
    binary = Path(sys.argv[1]).resolve(strict=True)
    admin = password()
    cid = run(
        "run",
        "--pull=never",
        "-d",
        "--network=none",
        "--memory=2304m",
        "--cpus=1.5",
        "-e",
        "ACCEPT_EULA=Y",
        "-e",
        "MSSQL_PID=Developer",
        "-e",
        "MSSQL_MEMORY_LIMIT_MB=1536",
        "-e",
        "MSSQL_SA_PASSWORD",
        IMAGE,
        env=dict(os.environ, MSSQL_SA_PASSWORD=admin),
    ).stdout.strip()
    try:
        test(cid, admin, binary)
    finally:
        run("rm", "-fv", cid)

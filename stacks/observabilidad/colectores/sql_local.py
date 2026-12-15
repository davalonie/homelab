"""Lector del LXC de SQL. La contraseña y el nombre de la base se quedan en origen."""

import re
import subprocess
from pathlib import Path

SECRET = Path("/etc/homelab-sql/lector")
PROJECT = [
    "--filter",
    "label=com.docker.compose.project=sqlserver",
    "--filter",
    "label=com.docker.compose.service=database",
]
SQLCMD = "/opt/mssql-tools18/bin/sqlcmd -S tcp:127.0.0.1,1433 -C -x -b -l 3 -t 5 -h -1 -W -s '|'"
READ = """
SET NOCOUNT ON;
SET DEADLOCK_PRIORITY LOW;
SET LOCK_TIMEOUT 1000;
IF ISNULL(HAS_PERMS_BY_NAME(NULL,NULL,'VIEW SERVER PERFORMANCE STATE'),1) <> 0
    THROW 51000, 'Permisos inesperados', 1;
BEGIN TRY
    EXEC dbo.ResumenObservabilidad;
END TRY
BEGIN CATCH
    SELECT 'X';
END CATCH;
BEGIN TRY
    EXEC dbo.RecursosObservabilidad;
END TRY
BEGIN CATCH
    SELECT 'X';
END CATCH;
GO
"""


def container():
    cid = subprocess.check_output(["docker", "ps", "-q", *PROJECT], text=True, timeout=3).strip()
    if not re.fullmatch("[0-9a-f]{12}", cid):
        raise ValueError("Se requiere una sola instancia de Compose")
    return cid


def credentials():
    st = SECRET.lstat()
    if st.st_uid != 0 or st.st_mode != 0o100600:
        raise ValueError("Credencial desprotegida")
    suffix, password = SECRET.read_text().splitlines()
    if not re.fullmatch("[0-9a-f]{16}", suffix) or not re.fullmatch("Az9_[0-9a-f]{48}", password):
        raise ValueError("Credencial incorrecta")
    return suffix, password


def read(cid, suffix, password):
    # La clave se entrega a sqlcmd por entrada estándar y entorno del proceso efímero.
    command = (
        "IFS= read -r SQLCMDPASSWORD; export SQLCMDPASSWORD; exec " + SQLCMD + " -U HomelabLector_" + suffix
    )
    return subprocess.run(
        ["docker", "exec", "-i", cid, "sh", "-ec", command],
        input=(password + "\n" + READ).encode(),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=10,
        check=True,
    ).stdout


if __name__ == "__main__":
    result = read(container(), *credentials())
    if not re.fullmatch(rb"[0-9.|X\r\n]{1,768}", result):
        raise ValueError("Respuesta inesperada")
    print(result.decode("ascii").strip())

"""Instala o retira la cuenta desde el LXC que aloja el único SQL Server de Compose."""

import argparse
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "propuestas"), str(ROOT / "colectores")]
from ensayo_mssql import alta, baja
from sql_local import SECRET, SQLCMD, container, credentials, read


def admin(cid, batch):
    command = 'export SQLCMDPASSWORD="$MSSQL_SA_PASSWORD"; exec ' + SQLCMD + " -U sa"
    reply = subprocess.run(
        ["docker", "exec", "-i", cid, "sh", "-ec", command],
        input="SET NOCOUNT ON;\n" + batch + "\nGO\n",
        text=True,
        capture_output=True,
        check=False,
        timeout=18,
    )
    if reply.returncode:
        codes = re.findall(
            r"Msg ([0-9]+), Level [0-9]+, State [0-9]+.*Line ([0-9]+)", reply.stdout + reply.stderr
        )
        raise RuntimeError(f"Revisar el catálogo SQL, códigos y líneas {codes}")
    return reply.stdout.strip().splitlines()


def run(action):
    if os.geteuid() != 0:
        raise PermissionError("Se requiere administración local")
    os.umask(0o077)
    cid = container()
    rows = admin(
        cid,
        """IF (SELECT COUNT(*) FROM sys.databases WHERE database_id>4)<>1
        THROW 51000, 'Se requiere una sola base de usuario',1;
        SELECT QUOTENAME(name) FROM sys.databases WHERE database_id>4 AND state=0 AND is_read_only=0;
        SELECT COUNT(*) FROM sys.dm_exec_sessions s
        LEFT JOIN sys.dm_exec_connections c ON s.session_id=c.session_id
        WHERE s.is_user_process=1 AND s.session_id<>@@SPID AND
        (ISNULL(c.client_net_address,'') NOT IN ('127.0.0.1','::1','<local machine>')
         OR s.status<>'sleeping' OR s.open_transaction_count<>0);""",
    )
    if len(rows) != 2 or not re.fullmatch(r"\[[^\r\n\x00]+\]", rows[0]) or rows[1] != "0":
        raise RuntimeError("Base no disponible o hay clientes activos")
    use = "USE " + rows[0] + ";\n"
    if action == "alta":
        SECRET.parent.mkdir(mode=0o700, exist_ok=True)
        st = SECRET.parent.lstat()
        if st.st_uid != 0 or st.st_mode != 0o40700:
            raise PermissionError("Directorio de secretos")
        suffix, password = secrets.token_hex(8), "Az9_" + secrets.token_hex(24)
        with SECRET.open("x") as f:
            f.write(suffix + "\n" + password + "\n")
            f.flush()
            os.fsync(f.fileno())
        # En caso de desconexión conservar la identidad para una retirada verificada.
        if admin(cid, use + alta(suffix, password))[-1] != "Instalado":
            raise RuntimeError("Comprobar el alta")
        rows = read(cid, *credentials()).splitlines()
        if [len(row.split(b"|")) for row in rows] != [5, 9]:
            raise RuntimeError("Lectura incompleta")
        print("Alta verificada, dos filas y 14 indicadores")
    else:
        suffix, _ = credentials()
        if admin(cid, use + baja(suffix))[-1] != "Retirado":
            raise RuntimeError("Comprobar la retirada")
        SECRET.unlink()
        print("Retirada verificada")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["alta", "baja"])
    run(parser.parse_args().action)

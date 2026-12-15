"""Prueba de migración, reversión y recuperación en frío, solo con un volumen local nuevo y datos sintéticos."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import secrets
import socket
import tempfile
import time

from migrar import BASE, DATA, apagar, consulta, disponible, docker, exigir, huella, inspeccion, inventario, migrar


def probar_cliente(ident):
    with ThreadPoolExecutor(max_workers=1) as pool:
        sesion = pool.submit(consulta, ident, """USE Prueba;
BEGIN TRANSACTION;
UPDATE muestra SET valor='pendiente' WHERE id=1;
WAITFOR DELAY '00:00:06';
ROLLBACK;
""")
        for _ in range(20):
            if consulta(ident, """SELECT COUNT(*) FROM sys.dm_exec_sessions
WHERE is_user_process=1 AND session_id<>@@SPID AND open_transaction_count>0;""") == "1":
                break
            time.sleep(.1)
        else:
            raise RuntimeError("No se pudo observar la transacción de prueba")
        try:
            inventario(ident)
        except RuntimeError:
            exigir(not sesion.done(), "La transacción terminó antes del control")
        else:
            raise RuntimeError("Se habría permitido un corte con un cliente activo")
        sesion.result()
    exigir(inventario(ident) == "Prueba", "La instancia no quedó libre")
    verificar_filas(ident)
    print("CLIENTE_PROTEGIDO", flush=True)


def verificar_filas(ident):
    exigir(consulta(ident, """SELECT COUNT(*) FROM Prueba.dbo.muestra
WHERE id BETWEEN 1 AND 10000 AND valor=REPLICATE('x', 1800);""") == "10000",
           "Los datos recuperados difieren de la prueba")


def recuperar_en_frio(imagen, reserva, env, host):
    for nombre in ("instancia.tar", "completa.bak"):
        exigir(huella(reserva / nombre) + "  " + nombre in (reserva / "SHA256SUMS").read_text().splitlines(),
               "La huella de la reserva no coincide")
    # Volumen anónimo nuevo. Nunca extraer en el volumen que usa el motor de prueba.
    clon = docker("create", "--network", "none", "--hostname", host, "-v", DATA,
                  "-e", "ACCEPT_EULA", "-e", "MSSQL_PID", "-e", "MSSQL_SA_PASSWORD", imagen, env=env)
    try:
        docker("run", "--rm", "--network", "none", "--user", "0:0", "--volumes-from", clon,
               "--mount", f"type=bind,source={reserva / 'instancia.tar'},target=/tmp/instancia.tar,readonly",
               "--entrypoint", "/usr/bin/tar", imagen, "-C", DATA, "-xf", "/tmp/instancia.tar")
        docker("start", clon)
        disponible(clon)
        verificar_filas(clon)
        consulta(clon, "DBCC CHECKDB (Prueba) WITH NO_INFOMSGS, ALL_ERRORMSGS;")
        apagar(clon)
        print("COPIA_FRIA_OK", flush=True)
    finally:
        docker("rm", "-fv", clon)


def ensayo():
    exigir(not os.environ.get("DOCKER_HOST") and
           docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}").startswith("unix://"),
           "Se requiere Docker local")
    proyecto = "pruebasql" + secrets.token_hex(6)
    imagen = next(l.split()[1] for l in (BASE / "compose.yaml").read_text().splitlines()
                  if l.strip().startswith("image:"))
    docker("image", "inspect", imagen)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    with tempfile.TemporaryDirectory() as carpeta:
        raiz = Path(carpeta)
        volumen = proyecto + "-datos"
        exigir(not docker("volume", "ls", "-q", "--filter", "name=^" + volumen + "$"),
               "El volumen de prueba ya existe")
        docker("volume", "create", "--label", "ensayo=" + proyecto, volumen)
        try:
            env = dict(os.environ, ACCEPT_EULA="Y", MSSQL_PID="Developer",
                       MSSQL_SA_PASSWORD="a$A7!#" + secrets.token_hex(16))
            original = docker("run", "-d", "--name", proyecto, "--restart", "unless-stopped",
                              "-e", "ACCEPT_EULA", "-e", "MSSQL_PID", "-e", "MSSQL_SA_PASSWORD",
                              "-v", volumen + ":/var/opt/mssql", "-p", f"127.0.0.1:{puerto}:1433",
                              imagen, env=env)
            disponible(original)
            consulta(original, "CREATE DATABASE Prueba;")
            consulta(original, """USE Prueba;
CREATE TABLE muestra (id int not null primary key, valor varchar(2000) not null);
INSERT INTO muestra SELECT TOP (10000) ROW_NUMBER() OVER (ORDER BY (SELECT NULL)),
REPLICATE('x', 1800) FROM sys.all_objects a CROSS JOIN sys.all_objects b;
""")
            probar_cliente(original)
            migrar(proyecto, volumen, raiz / "stack", raiz / "reserva",
                   proyecto, ensayo_reversion=True)
            exigir(inspeccion(proyecto)["Id"] == original, "No volvió la instancia de prueba")
            verificar_filas(original)
            exigir(inspeccion(original)["HostConfig"]["RestartPolicy"]["Name"] == "unless-stopped",
                   "La reversión cambió la política de reinicio")
            apagar(original)
            recuperar_en_frio(imagen, raiz / "reserva", env, original[:12])
        finally:
            etiqueta = docker("volume", "inspect", volumen, "--format", '{{index .Labels "ensayo"}}')
            exigir(etiqueta == proyecto, "El volumen no pertenece a la prueba")
            for ident in docker("ps", "-aq", "--no-trunc", "--filter", "volume=" + volumen).splitlines():
                exigir(inspeccion(ident)["Name"].startswith("/" + proyecto), "Contenedor inesperado")
                docker("rm", "-f", ident)
            docker("volume", "rm", volumen)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--acepto-licencia-developer", required=True, action="store_true")
    parser.parse_args()
    ensayo()

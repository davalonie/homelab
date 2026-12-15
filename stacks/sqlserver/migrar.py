"""Migración acotada de una instancia Developer independiente con una base de usuario."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tarfile
import time

BASE = Path(__file__).resolve().parent
DATA = "/var/opt/mssql"
PASSWORD = "MSSQL_SA_PASSWORD"
SQL = ["sh", "-ec", 'export SQLCMDPASSWORD="$MSSQL_SA_PASSWORD"; '
       'exec /opt/mssql-tools18/bin/sqlcmd -S 127.0.0.1,1433 -U sa -C -l 4 -t 90 -b -h -1 -W -x']
LIBRE = """
IF EXISTS (
 SELECT 1 FROM sys.dm_exec_sessions s
 LEFT JOIN sys.dm_exec_connections c ON s.session_id=c.session_id
 WHERE s.is_user_process=1 AND s.session_id<>@@SPID AND
 (ISNULL(c.client_net_address,'') NOT IN ('127.0.0.1','::1','<local machine>')
  OR ISNULL(s.host_name,'')<>CONVERT(nvarchar(128),SERVERPROPERTY('MachineName'))
  OR s.status<>'sleeping' OR s.open_transaction_count<>0)
) THROW 51000, 'Clientes o transacciones', 1;
IF EXISTS (SELECT 1 FROM sys.dm_tran_active_transactions WHERE transaction_type=4)
 THROW 51000, 'Transacciones distribuidas', 1;
"""


def exigir(condicion, motivo):
    if not condicion:
        raise ValueError(motivo)


def docker(*args, entrada=None, archivo=None, espera=45, env=None):
    r = subprocess.run(["docker", *args], input=entrada, stdout=archivo or subprocess.PIPE,
                       stderr=subprocess.PIPE, timeout=espera, env=env)
    if r.returncode:
        # La salida de Compose, inspect y sqlcmd puede contener datos privados.
        raise RuntimeError("Falló Docker " + args[0])
    return "" if archivo else r.stdout.decode().strip()


def inspeccion(nombre):
    return json.loads(docker("container", "inspect", nombre))[0]


def consulta(nombre, texto, espera=105):
    return docker("exec", "-i", nombre, *SQL, entrada=("SET NOCOUNT ON;\n" + texto +
                  "\nGO\n").encode(), espera=espera)


def disponible(nombre):
    limite = time.monotonic() + 70
    while time.monotonic() < limite:
        try:
            if consulta(nombre, "SELECT 1", 8) == "1":
                return
        except (RuntimeError, subprocess.TimeoutExpired):
            pass
        exigir(inspeccion(nombre)["State"]["Running"], "El motor no arrancó")
        time.sleep(2)
    raise RuntimeError("Tiempo de arranque agotado")


def inventario(nombre):
    db = consulta(nombre, LIBRE + """
IF (SELECT COUNT(*) FROM sys.databases)<>5 OR EXISTS
 (SELECT 1 FROM sys.databases WHERE state<>0 OR is_encrypted=1 OR is_read_only=1)
 THROW 51000,'Inventario no compatible',1;
IF EXISTS (SELECT 1 FROM sys.master_files WHERE physical_name NOT LIKE '/var/opt/mssql/data/%'
 OR type NOT IN (0,1)) OR EXISTS (SELECT 1 FROM msdb.dbo.sysjobs WHERE enabled=1)
 THROW 51000,'Ficheros o tareas no compatibles',1;
SELECT name FROM sys.databases WHERE database_id>4;
""")
    exigir(re.fullmatch(r"[A-Za-z0-9_]{1,120}", db), "Revisar el catálogo y las sesiones")
    return db


def resumen(nombre, db):
    return consulta(nombre, f"""USE [{db}];
SELECT CONVERT(varchar(40),SERVERPROPERTY('ProductVersion')), DB_NAME(),
 COUNT_BIG(DISTINCT t.object_id), COALESCE(SUM(p.rows),0)
 FROM sys.tables t JOIN sys.partitions p ON t.object_id=p.object_id WHERE p.index_id IN (0,1);
""")


def huella(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def entorno(info):
    return dict(v.split("=", 1) for v in info["Config"]["Env"])


def preparar(info, nombre, volumen, carpeta, proyecto):
    config, host = info["Config"], info["HostConfig"]
    env = entorno(info)
    exigir(env.get("ACCEPT_EULA") == "Y" and env.get("MSSQL_PID") == "Developer",
           "Se requiere una instalación Developer ya autorizada")
    exigir(host["NetworkMode"] == "bridge" and host["RestartPolicy"]["Name"] == "unless-stopped"
           and not host["AutoRemove"] and not host["Privileged"] and not host["Memory"]
           and not host["CapAdd"] and not host["ExtraHosts"] and not host["SecurityOpt"]
           and not any(host.get(k) for k in ("NanoCpus", "CpuQuota", "CpuShares", "CpusetCpus",
                       "ReadonlyRootfs", "Devices", "Dns", "PidsLimit", "CapDrop", "PidMode"))
           and host.get("ShmSize", 2**26) == 2**26 and not host["Ulimits"] and host["LogConfig"] == {"Type": "json-file", "Config": {}}
           and not config.get("Healthcheck") and not config.get("Domainname")
           and config["Hostname"] == info["Id"][:12]
           and not any(k.startswith("com.docker.compose.") for k in (config.get("Labels") or {})),
           "Configuración independiente no compatible")
    montaje, = info["Mounts"]
    exigir(montaje["Type"] == "volume" and montaje["Name"] == volumen
           and montaje["RW"] and montaje["Destination"] == DATA and montaje["Driver"] == "local",
           "Revisar el volumen")
    publicacion = host["PortBindings"]
    exigir(set(publicacion) == {"1433/tcp"}, "Revisar los puertos")
    puerto, = publicacion["1433/tcp"]
    ip, numero = puerto["HostIp"], puerto["HostPort"]
    exigir(ip in ("", "127.0.0.1") and numero.isdigit(), "Escucha no admitida")
    publicar = (ip + ":" if ip else "") + numero + ":1433"
    exigir(not docker("ps", "-aq", "--filter", "label=com.docker.compose.project=" + proyecto),
           "Ya existe ese proyecto")
    exigir(docker("ps", "-aq", "--no-trunc", "--filter", "volume=" + volumen) == info["Id"],
           "El volumen no es exclusivo")
    exigir(not docker("diff", info["Id"]), "Hay cambios en la capa del contenedor")
    carpeta.mkdir(mode=0o700)
    shutil.copyfile(BASE / "compose.yaml", carpeta / "compose.yaml")
    clave = env[PASSWORD]
    exigir(clave.isascii() and clave.isprintable() and "'" not in clave and not clave.endswith("\\"),
           "La contraseña no es representable de forma segura")
    (carpeta / ".env").write_text(f"ACCEPT_EULA=Y\nSQLSERVER_VOLUME={volumen}\n"
                                  f"{PASSWORD}='{clave}'\n")
    (carpeta / ".env").chmod(0o600)
    (carpeta / "compose.override.yaml").write_text(f"""services:
  database:
    container_name: {nombre}
    hostname: "{config['Hostname']}"
    network_mode: bridge
    stop_grace_period: 60s
    ports: !override
      - "{publicar}"
""")
    compose = ["compose", "--project-directory", str(carpeta), "-p", proyecto]
    modelo = json.loads(docker(*compose, "config", "--format", "json"))
    nuevo = modelo["services"]["database"]
    imagen = nuevo["image"]
    base = json.loads(docker("image", "inspect", imagen))[0]
    exigir(base["Id"] == info["Image"] and imagen.endswith("@" + info["Image"]),
           "Imagen diferente")
    esperado = entorno(base) | nuevo["environment"]
    # Algunas versiones de «compose config» vuelven a escapar $ para serializar YAML/JSON.
    # Se contrasta el valor literal en el contenedor creado antes de arrancarlo.
    if esperado[PASSWORD] == clave.replace("$", "$$"):
        esperado[PASSWORD] = clave
    exigir(esperado == env and all((config.get(k) or None) == (base["Config"].get(k) or None)
           for k in ("User", "Entrypoint", "Cmd", "WorkingDir")), "Cambios en el entorno")
    destino, = nuevo["ports"]
    exigir(destino["target"] == 1433 and str(destino["published"]) == numero
           and (destino.get("host_ip") or "") == ip and destino["protocol"] == "tcp"
           and nuevo["hostname"] == config["Hostname"] and nuevo["container_name"] == nombre
           and nuevo["network_mode"] == "bridge", "No se conserva la escucha")
    exigir(modelo["volumes"]["mssql"] == {"external": True, "name": volumen}
           and nuevo["volumes"][0]["target"] == DATA and nuevo["volumes"][0]["source"] == "mssql",
           "El modelo no conserva el volumen externo")
    return compose, imagen


def copia(nombre, db, reserva):
    bak = reserva / "completa.bak"
    ruta = DATA + "/data/corte-" + secrets.token_hex(8) + ".bak"
    consulta(nombre, LIBRE + f"""
BACKUP DATABASE [{db}] TO DISK=N'{ruta}' WITH COPY_ONLY, CHECKSUM;
RESTORE VERIFYONLY FROM DISK=N'{ruta}' WITH CHECKSUM;
""")
    with bak.open("xb") as f:
        docker("exec", nombre, "cat", ruta, archivo=f, espera=90)
        os.fsync(f.fileno())
    exigir(huella(bak) == docker("exec", nombre, "sha256sum", ruta).split()[0],
           "Error de transferencia local")
    docker("exec", nombre, "rm", "--", ruta)
    return bak


def en_frio(imagen, volumen, reserva):
    exigir(not docker("ps", "-q", "--filter", "volume=" + volumen), "Volumen ocupado")
    tar = reserva / "instancia.tar"
    with tar.open("xb") as f:
        docker("run", "--rm", "--network", "none", "--read-only", "--user", "0:0",
               "--mount", "type=volume,source=" + volumen + ",target=/origen,readonly",
               "--entrypoint", "/usr/bin/tar", imagen, "-C", "/origen", "-cf", "-", ".",
               archivo=f, espera=90)
        os.fsync(f.fileno())
    with tarfile.open(tar) as contenido:
        exigir(contenido.getmember("./data/master.mdf").size > 0, "Copia fría incompleta")
    (reserva / "SHA256SUMS").write_text("".join(
        huella(p) + "  " + p.name + "\n" for p in (tar, reserva / "completa.bak")))


def apagar(ident, comprobar_clientes=False):
    # El lanzador de esta imagen no reenvía SIGTERM al motor. No forzar SIGKILL.
    if comprobar_clientes:
        consulta(ident, LIBRE)
    verificar = """
        set -- $(cat /proc/1/task/1/children)
        test "$#" -eq 1
        test "$(cat /proc/$1/comm)" = sqlservr
    """
    docker("exec", ident, "sh", "-ec", verificar)
    docker("update", "--restart=no", ident)
    docker("exec", ident, "sh", "-ec", verificar + 'kill -TERM "$1"')
    exigir(docker("wait", ident, espera=65) == "0", "SQL Server no salió limpiamente")


def restaurar(imagen, bak, db, esperado):
    # La carpeta superior 0700 restringe el fichero al operador. SQL lo monta solo en lectura.
    tmp = "restauracion-" + secrets.token_hex(8)
    env = dict(os.environ, ACCEPT_EULA="Y", MSSQL_PID="Developer",
               MSSQL_SA_PASSWORD="aA7!" + secrets.token_hex(22))
    bak.chmod(0o444)
    try:
        ident = docker("create", "--network", "none", "--name", tmp,
                       "--mount", f"type=bind,source={bak},target=/tmp/copia.bak,readonly",
                       "-e", "ACCEPT_EULA", "-e", "MSSQL_PID", "-e", PASSWORD, imagen, env=env)
        try:
            docker("start", ident)
            disponible(ident)
            consulta(ident, f"""
RESTORE DATABASE [{db}] FROM DISK=N'/tmp/copia.bak' WITH CHECKSUM, RECOVERY;
DBCC CHECKDB ([{db}]) WITH NO_INFOMSGS, ALL_ERRORMSGS;
""")
            exigir(resumen(ident, db) == esperado, "El inventario restaurado difiere")
        finally:
            # El entorno temporal nunca monta el volumen del origen.
            if inspeccion(ident)["State"]["Running"]:
                try:
                    apagar(ident)
                except (RuntimeError, ValueError, subprocess.TimeoutExpired):
                    docker("stop", "-t", "10", ident, espera=20)
            docker("rm", ident)
    finally:
        bak.chmod(0o600)


def puertos(info):
    return {puerto: sorted((v["HostIp"], v["HostPort"]) for v in enlaces or [])
            for puerto, enlaces in info["NetworkSettings"]["Ports"].items()}


def validar_contenedor(antes, despues, proyecto, creado=False):
    etiquetas = despues["Config"]["Labels"]
    exigir(etiquetas.get("com.docker.compose.project") == proyecto
           and etiquetas.get("com.docker.compose.service") == "database"
           and etiquetas.get("com.docker.compose.container-number") == "1",
           "Faltan etiquetas Compose")
    exigir(antes["Image"] == despues["Image"] and entorno(antes) == entorno(despues)
           and antes["Config"]["Hostname"] == despues["Config"]["Hostname"]
           and antes["HostConfig"]["NetworkMode"] == despues["HostConfig"]["NetworkMode"]
           and antes["HostConfig"]["RestartPolicy"] == despues["HostConfig"]["RestartPolicy"]
           and (creado or puertos(antes) == puertos(despues))
           and len(despues["Mounts"]) == 1 and despues["Mounts"][0]["RW"]
           and all(antes["Mounts"][0][k] == despues["Mounts"][0][k]
                   for k in ("Type", "Name", "Source", "Destination")),
           "El contenedor difiere del original")


def migrar(nombre, volumen, destino, reserva, proyecto, ensayo_reversion=False):
    inicio = time.monotonic()

    def paso(texto):
        print(f"+{time.monotonic()-inicio:.1f}s {texto}", flush=True)

    exigir(not any(k.startswith("COMPOSE_") or k in (PASSWORD, "SQLSERVER_VOLUME", "ACCEPT_EULA")
                   for k in os.environ), "Usar un entorno limpio")
    exigir(all(re.fullmatch(r"[a-z][a-z0-9_-]{0,50}", n) for n in (nombre, volumen, proyecto)),
           "Identificadores no compatibles")
    exigir(not os.environ.get("DOCKER_HOST") and docker("context", "inspect",
           "--format", "{{.Endpoints.docker.Host}}").startswith("unix://"), "Se requiere Docker local")
    exigir(destino != reserva and not destino.exists() and not reserva.exists(), "Destinos ya existentes")
    exigir(not docker("ps", "-aq", "--filter", "name=^/" + nombre + "-anterior-"),
           "Hay una reversión anterior que revisar")
    exigir(shutil.disk_usage(reserva.parent).free > 4 * 1024**3, "Espacio bajo")
    info = inspeccion(nombre)
    original = info["Id"]
    exigir(info["State"]["Running"], "El origen debe estar en ejecución")
    db = inventario(original)
    esperado = resumen(original, db)
    identidad = consulta(original, "SELECT @@SERVERNAME, SERVERPROPERTY('MachineName');")
    compose, imagen = preparar(info, nombre, volumen, destino, proyecto)
    paso("Modelo verificado con la imagen local, el volumen y la escucha originales")
    reserva.mkdir(mode=0o700)
    bak = copia(original, db, reserva)
    paso("Copia nativa verificada y conservada")
    exigir(inventario(original) == db and resumen(original, db) == esperado,
           "Hay clientes o cambios durante la copia")
    anterior = nombre + "-anterior-" + secrets.token_hex(4)
    exigir(inspeccion(nombre)["Id"] == original, "El origen ha cambiado")
    exigir(docker("ps", "-q", "--no-trunc", "--filter", "volume=" + volumen) == original,
           "Uso concurrente del volumen")
    consulta(original, LIBRE)
    paso("Comienza la pausa")
    renombrado = False
    confirmado = False
    try:
        apagar(original, comprobar_clientes=True)
        estado = inspeccion(original)["State"]
        exigir(not estado["Running"] and not estado["OOMKilled"] and estado["ExitCode"] == 0,
               "Revisar el apagado del origen")
        en_frio(imagen, volumen, reserva)
        paso("Copia en frío y sumas SHA-256 listas")
        restaurar(imagen, bak, db, esperado)
        paso("Restauración aislada, recuentos y CHECKDB correctos")
        docker("rename", original, anterior)
        renombrado = True
        exigir(not docker("ps", "-q", "--filter", "volume=" + volumen), "Volumen ocupado")
        docker(*compose, "create", "--no-build", "--pull", "never", "database", espera=65)
        validar_contenedor(info, inspeccion(nombre), proyecto, creado=True)
        docker(*compose, "start", "database", espera=65)
        disponible(nombre)
        validar_contenedor(info, inspeccion(nombre), proyecto)
        exigir(consulta(nombre, "SELECT @@SERVERNAME, SERVERPROPERTY('MachineName');") == identidad
               and resumen(nombre, db) == esperado
               and consulta(nombre, "SELECT COUNT(*) FROM sys.databases WHERE state=0;") == "5",
               "Error al validar la instancia migrada")
        paso("Comprobación de identidad, bases, tablas, filas y etiquetas correcta")
        if not ensayo_reversion:
            confirmado = True
            paso("MIGRACION_OK")
            return
    except BaseException:
        paso("Fallo en el ensayo o la migración")
        raise
    finally:
        if not confirmado:
            paso("Recuperando la instancia original")
            if renombrado:
                if docker("ps", "-aq", "--filter", "name=^/" + nombre + "$"):
                    nuevo = inspeccion(nombre)
                    exigir(nuevo["Config"]["Labels"].get("com.docker.compose.project") == proyecto,
                           "Contenedor inesperado")
                    if nuevo["State"]["Running"]:
                        apagar(nuevo["Id"])
                    docker("rename", nuevo["Id"], nombre + "-retirado-" + secrets.token_hex(4))
                docker("rename", original, nombre)
            docker("update", "--restart=unless-stopped", original)
            if not inspeccion(original)["State"]["Running"]:
                exigir(not docker("ps", "-q", "--filter", "volume=" + volumen), "Volumen ocupado")
                docker("start", original)
            disponible(original)
            exigir(resumen(original, db) == esperado, "Verificar el origen")
            paso("REVERSION_OK")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nombre")
    parser.add_argument("volumen")
    parser.add_argument("destino", type=Path)
    parser.add_argument("reserva", type=Path)
    parser.add_argument("--aplicar", action="store_true", required=True)
    args = parser.parse_args()
    migrar(args.nombre, args.volumen, args.destino.resolve(), args.reserva.resolve(), "sqlserver")

"""Normalización local de la auditoría. El detalle privado admite solo fragmentos técnicos validados."""

import datetime
import hashlib
import hmac
import json
import os
import re
import time
from collections import Counter
from pathlib import Path

import original
from actividad import alias, direccion_ip

ADMIN = {
    "user.create": "alta",
    "user.delete": "baja",
    "user.update": "editar",
    "user.profile_update": "editar",
    "user.password_reset": "reset",
    "user.password_change": "clave",
    "server.command": "comando",
}
MOTIVOS = {
    "no_password": "sin_clave",
    "bad_credentials": "credenciales",
    "unknown_user": "desconocido",
    "rate_limited": "limite",
}


def auditoria(db, cursores, ahora):
    """Solo el hijo de lectura abre SQLite. Los cursores son locales."""
    filas = []
    nuevos = {}
    for tabla, campo, ip in (
        ("login_events", "result, failure_reason", "ip"),
        ("admin_audit", "action, NULL", "actor_ip"),
    ):
        fin = db.execute(f"SELECT coalesce(max(id),0) FROM {tabla}").fetchone()[0]
        nuevos[tabla] = fin
        anterior = cursores.get(tabla)
        if anterior is None or fin < anterior:
            # La primera ronda no reproduce acciones antiguas.
            continue
        items = db.execute(
            f"SELECT created_at, {campo}, {ip} FROM {tabla} WHERE id>? AND id<=? ORDER BY id DESC LIMIT 97",
            (anterior, fin),
        ).fetchall()
        if len(items) > 96:
            filas.append([ahora, "rd_admin_recorte", ""])
        for t, accion, motivo, addr in items[:96]:
            if tabla == "login_events":
                codigo = "login" if accion == "success" else MOTIVOS.get(motivo, "fallo")
            else:
                familia = (accion or "").split(".")[0]
                codigo = ADMIN.get(
                    accion,
                    {
                        "user_group": "grupo",
                        "device": "equipo",
                        "device_group": "equipo",
                        "address_book": "agenda",
                        "settings": "ajuste",
                    }.get(familia, "admin"),
                )
            filas.append([t, codigo, addr, original.auditoria(tabla, accion, motivo)])
    return nuevos, filas


def direccion(extremo):
    return extremo.rsplit(":", 1)[0].strip("[]")


def clasificar(texto):
    # El panel puede registrar datos del cliente. El prefijo identifica al emisor
    # y solo el nivel declarado del JSON decide si es una advertencia.
    msg = texto.decode(errors="replace").lower()
    if msg.startswith("[hbbs]"):
        comp = "hbbs"
    elif msg.startswith("[hbbr]"):
        comp = "hbbr"
    elif "{" in msg:
        try:
            nivel = json.loads(msg[msg.index("{") :]).get("level")
        except (ValueError, AttributeError, RecursionError):
            nivel = None
        return "Panel", nivel or "", nivel in ("warn", "error", "fatal", "panic")
    else:
        comp = "hbbs" if "hbbs" in msg else "hbbr" if "hbbr" in msg else "Panel"
    return comp, msg, bool(re.search(r"\b(warn|error|fatal|panic)\b", msg))


def rechazos_upstream(archivo=Path("/var/log/nginx/error.log")):
    """Lee una vez por ronda con 502. Solo conserva claves de cotejo en memoria."""
    try:
        with archivo.open("rb") as f:
            f.seek(max(0, os.fstat(f.fileno()).st_size - 65536))
            texto = f.read(65536).decode(errors="replace")
    except OSError:
        return set()
    patron = (
        r"^([0-9/]{10} [0-9:]{8}) \[error\] \d+#\d+: \*(\d+) "
        r"connect\(\) failed \(111: Connection refused\) while connecting to upstream, client: "
        r'([0-9a-fA-F.:]+), server: [^,\n]*, request: "[^"\n]*", upstream: "https?://[^/,"\s]+:21114/'
    )
    return set(re.findall(patron, texto, re.M))


def codigo_http(campos, rechazos):
    codigo = campos[2]
    if (
        codigo == "401"
        and len(campos) == 10
        and campos[8] in ("sesion", "aprobaciones", "informacion", "login")
    ):
        return "401_" + campos[8]
    if codigo == "502" and len(campos) == 10:
        fin = int(float(campos[0]))
        for t in (fin, fin - 1):
            instante = time.strftime("%Y/%m/%d %H:%M:%S", time.localtime(t))
            if (instante, campos[9], campos[7]) in rechazos:
                return "502_rechazo"
    if codigo.startswith("5") and codigo not in ("500", "502", "503", "504"):
        return "5xx"
    return codigo


class Detalle:
    def __init__(self, base):
        self.base = base
        self.investigar = (base / "investigar").is_file()
        self.clave = (base / "origen.key").read_bytes()
        if len(self.clave) != 32:
            raise ValueError()
        self.path = base / "detalle.json"
        self.estado = json.loads(self.path.read_bytes()) if self.path.exists() else {}
        self.filas = []
        self.rechazos = None
        self.accesos = None
        self.http = Counter()
        self.tipos = {}
        self.fin = int(time.time() * 1000)
        self.recorte = False
        self.relay = {
            k: v for k, v in self.estado.get("relay", {}).items() if v[0] > self.fin - 86400000
        }

    def agregar(self, t, codigo, addr="", texto=None):
        if type(t) != int or not self.fin - 400000 <= t <= int(time.time() * 1000) + 500:
            self.recorte = True
            return
        if len(self.filas) >= 192:
            self.recorte = True
            return
        fila = [t, codigo, alias(self.clave, addr)]
        ip = direccion_ip(addr)
        if self.investigar and ip is not None:
            fila.append(str(ip))
        if self.investigar and texto is not None and original.permitido(texto):
            if len(fila) == 3:
                fila.append("-")
            fila.append(texto)
        self.filas.append(fila)

    def registros(self, datos):
        self.estado["cursores"], filas = datos
        for fila in filas:
            self.agregar(*fila)

    def nginx(self, campos):
        codigo = campos[2]
        if self.investigar:
            clave = int(float(campos[0])), codigo
            self.http[clave] += 1
            if codigo.startswith("2"):
                from seguridad import tipo_2xx

                self.tipos.setdefault(clave, Counter())[tipo_2xx(campos)] += 1
        if codigo == "502" and len(campos) == 10 and self.rechazos is None:
            self.rechazos = rechazos_upstream()
        if codigo in ("401", "403", "429") or codigo.startswith("5"):
            tipo = codigo_http(campos, self.rechazos)
            if self.investigar and self.accesos is None:
                self.accesos = original.Accesos()
            self.agregar(
                int(float(campos[0]) * 1000),
                tipo,
                campos[7] if len(campos) >= 8 else "",
                self.accesos.buscar(campos, tipo) if self.accesos else None,
            )

    def motor(self, linea, clasificacion=None):
        marca, _, texto = linea.partition(b" ")
        t = int(
            datetime.datetime.fromisoformat(marca.decode().replace("Z", "+00:00")).timestamp()
            * 1000
        )
        comp, msg, aviso = clasificacion or clasificar(texto)

        def mensaje():
            return (
                original.motor(texto.decode(errors="replace").strip(), comp)
                if self.investigar
                else None
            )

        if comp == "hbbr":
            inicio = re.search(r"\brelayrequest (\S+) from (\S+)", msg)
            cierre = re.search(r"\brelay of (\S+) closed", msg)
            if inicio or cierre:
                extremo = inicio[2] if inicio else cierre[1]
                clave = hmac.new(
                    self.clave, b"relay:" + extremo.encode(), hashlib.sha256
                ).hexdigest()[:20]
                if inicio:
                    if "probe" not in inicio[1]:
                        self.agregar(t, "inicio", direccion(extremo), mensaje())
                        self.relay[clave] = [t, alias(self.clave, direccion(extremo))]
                elif self.relay.pop(clave, None):
                    self.agregar(t, "fin", direccion(extremo), mensaje())
        if not aviso:
            return
        m = re.search(r"\bfrom (\S+)", msg)
        addr = direccion(m[1]) if m else ""
        if comp == "hbbs" and re.search(
            r"\bauthentication failed from \S+ for peer .+ - invalid key\s*$", msg
        ):
            codigo = "clave_invalida"
        elif comp == "hbbs" and "must_login rejected" in msg:
            codigo = "sin_token" if "no token" in msg else "requiere_login"
        elif comp == "hbbs" and re.search(r"\b(register|registration)\b", msg):
            codigo = "registro"
        else:
            codigo = comp + (
                "_protocolo" if "protocol" in msg else "_warn" if "warn" in msg else "_error"
            )
        self.agregar(t, codigo, addr, mensaje())

    def cerrar(self, t):
        # Priorizar el acceso y la administración frente a una ráfaga HTTP.
        filas = sorted(self.filas, key=lambda x: (x[1][0].isdigit(), -x[0]))
        if len(filas) > 96 or self.recorte:
            filas = filas[:95] + [[t * 1000, "rd_motor_recorte", "-"]]
        # No desplazar accesos individuales por avisos agregados.
        if self.http and len(filas) < 96 and min(self.http)[0] >= t - 90:
            grupos = original.rafagas(self.http, tipos=self.tipos)
            if len(grupos) <= 96 - len(filas):
                for ip, texto in grupos:
                    filas.append([t * 1000, "ausentes", alias(self.clave, ip), ip, texto])
        actual = [t, sorted(filas)]
        anterior = self.estado.get("anterior")
        self.estado.update(anterior=actual, relay=dict(list(self.relay.items())[-256:]))
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.estado))
        os.replace(tmp, self.path)
        if anterior and t - 120 <= anterior[0] < t:
            if not self.investigar:
                anterior = [anterior[0], [f[:3] for f in anterior[1]]]
            return [anterior, actual]
        return [actual]

"""Fragmentos técnicos permitidos en el detalle privado de RustDesk."""

import json
import re
import time
from pathlib import Path

SIN_TEXTO = "Sin línea individual"
OCULTO = "Texto no disponible o de formato no reconocido"
RECHAZO = "connect() failed (111: Connection refused) while connecting to upstream"
RUTAS = {
    "401_sesion": "GET /api/v1/admin/auth/me",
    "401_aprobaciones": "GET /api/v1/admin/approvals",
    "401_informacion": "GET /api/v1/admin/about",
    "401_login": "POST /api/v1/admin/auth/login",
}
PETICIONES = (*RUTAS.values(), "GET /api/v1/events")
AVISOS = (
    "ID is invalid, generating new one",
    "hbb admin command",
    "reconcile: admin channel unreachable",
    "presence: hbbs unreachable, falling back to heartbeats",
)
MOTIVOS = (
    "unknown_user",
    "bad_credentials",
    "rate_limited",
    "no_password",
    "disabled",
    "invalid_totp",
    "bad_totp",
    "invalid_code",
    "invalid_token",
    "account_locked",
)
ACCIONES = (
    "user.create",
    "user.delete",
    "user.update",
    "user.profile_update",
    "user.password_reset",
    "user.password_change",
    "server.command",
)


def opciones(items):
    return "(" + "|".join(re.escape(v).replace(r"\ ", " ") for v in items) + ")"


# La misma gramática limita el emisor, el receptor y la segunda validación de Alloy.
# No se acepta texto arbitrario ni siquiera en campos de diagnóstico.
HTTP = (
    r'"(' + opciones(PETICIONES) + r"|(GET|POST|OPTIONS|HEAD|PUT|PATCH|DELETE) \[ruta omitida\])"
    r' HTTP/(1[.]0|1[.]1|2[.]0|3[.]0)" (401|403|429|5[0-9]{2}) [0-9]{1,12}'
)
PATRON = (
    "("
    + "|".join(
        [
            opciones((SIN_TEXTO, OCULTO, RECHAZO)),
            HTTP,
            r"login_events result=(success|failure|rate_limited)( failure_reason="
            + opciones(MOTIVOS)
            + ")?",
            r"admin_audit action=" + opciones(ACCIONES),
            r"(Authentication failed|MUST_LOGIN rejected) from \[origen\]( for peer (probe|\[oculto\]))? - (invalid key|no token)",
            r"Relayrequest \[oculto\] from \[origen\]|Relay of \[origen\] closed",
            opciones(AVISOS)
            + r"( · (control: hbbs: )?dial tcp \[destino\]: connect: connection refused)?",
        ]
    )
    + ")"
)


def permitido(texto):
    return isinstance(texto, str) and len(texto) <= 256 and bool(re.fullmatch(PATRON, texto))


def auditoria(tabla, accion, motivo):
    # La auditoría es SQLite. Solo se muestran los campos existentes y verificados.
    if tabla == "admin_audit" and accion in ACCIONES:
        return "admin_audit action=" + accion
    if tabla == "login_events" and accion in ("success", "failure", "rate_limited"):
        texto = "login_events result=" + accion
        if motivo in MOTIVOS:
            texto += " failure_reason=" + motivo
        return texto
    return OCULTO


def motor(texto, componente):
    """Conservar el fragmento original sin los prefijos ni los datos del cliente."""
    if componente == "Panel":
        try:
            d = json.loads(texto[texto.index("{") :])
        except (ValueError, RecursionError):
            return OCULTO
        if not isinstance(d, dict) or d.get("msg") not in AVISOS:
            return OCULTO
        mensaje = d["msg"]
        err = d.get("err")
        if isinstance(err, str):
            seguro = re.sub(r"dial tcp \S+: connect:", "dial tcp [destino]: connect:", err)
            if permitido(mensaje + " · " + seguro):
                return mensaje + " · " + seguro
        return mensaje
    m = re.search(
        r"\b(Authentication failed|MUST_LOGIN rejected) from \S+(?: for peer (.+?))? - (invalid key|no token)$",
        texto,
    )
    if m:
        peer = "" if not m[2] else " for peer " + ("probe" if m[2] == "probe" else "[oculto]")
        return m[1] + " from [origen]" + peer + " - " + m[3]
    if texto.endswith(AVISOS[0]):
        return AVISOS[0]
    if re.search(r"\bRelayrequest \S+ from \S+$", texto):
        return "Relayrequest [oculto] from [origen]"
    if re.search(r"\bRelay of \S+ closed$", texto):
        return "Relay of [origen] closed"
    return OCULTO


def acceso(linea):
    """Ignorar usuario, parámetros, cabeceras, agente y rutas no reconocidas."""
    m = re.match(
        r'^(\S+) \S+ \S+ \[([^\]]+)\] "(GET|POST|OPTIONS|HEAD|PUT|PATCH|DELETE) ([^ ?"]+)(?:\?[^ "]*)? (HTTP/[0-9.]+)" (401|403|429|5\d\d) (\d+) ',
        linea,
    )
    if not m:
        return None
    origen, instante, metodo, ruta, protocolo, estado, n = m.groups()
    operacion = metodo + " " + ruta
    if operacion not in PETICIONES:
        operacion = metodo + " [ruta omitida]"
    texto = f'"{operacion} {protocolo}" {estado} {n}'
    if permitido(texto):
        return (origen, instante, estado), texto
    return None


class Accesos:
    """Lectura acotada y diferida solo en rondas con incidencias HTTP."""

    def __init__(self, path=Path("/var/log/nginx/access.log")):
        self.indice = {}
        try:
            with path.open("rb") as f:
                fin = f.seek(0, 2)
                f.seek(max(0, fin - 131072))
                datos = f.read(131072)
        except OSError:
            return
        for linea in datos.splitlines():
            entrada = acceso(linea.decode(errors="replace"))
            if entrada:
                clave, texto = entrada
                self.indice.setdefault(clave, set()).add(texto)

    def buscar(self, campos, codigo):
        if codigo == "502_rechazo":
            return RECHAZO
        if len(campos) < 8 or campos[7] == "-":
            return OCULTO
        instante = time.strftime("%d/%b/%Y:%H:%M:%S %z", time.localtime(float(campos[0])))
        posibles = self.indice.get((campos[7], instante, campos[2]), set())
        if codigo in RUTAS:
            posibles = {v for v in posibles if v.startswith('"' + RUTAS[codigo] + " ")}
        return next(iter(posibles)) if len(posibles) == 1 else OCULTO


# Solo cifras y frases del catálogo. La dirección viaja en su campo habitual.
RAFAGA = (
    r"(Posible escaneo automatizado|Ráfaga HTTP 404) · [0-9]{1,5} peticiones en (<1|[0-9]{1,3}) s"
    r" · [0-9]{1,5} rutas · 2xx [0-9]{1,5} · 404 [0-9]{1,5} · 401 [0-9]{1,5}"
    r"( · otras [0-9]{1,5})?( · rutas sensibles)?"
    r"( · 2xx por tipo · API [0-9]{1,5} · HTML [0-9]{1,5} · estáticos [0-9]{1,5} · otros [0-9]{1,5})?"
)


def desglose(filas, tipos):
    """No repartir arbitrariamente los tipos entre IP que compartan segundo y estado."""
    from collections import Counter

    totales = Counter()
    exitos = Counter((t, e) for t, e, _ in filas if e.startswith("2"))
    for clave, n in exitos.items():
        conjunto = tipos.get(clave)
        if not conjunto or conjunto.total() < n:
            return ""
        if conjunto.total() == n:
            totales.update(conjunto)
        elif len(conjunto) == 1:
            totales[next(iter(conjunto))] += n
        else:
            return ""
    return (
        f" · 2xx por tipo · API {totales['api']} · HTML {totales['html']}"
        f" · estáticos {totales['estaticos']} · otros {totales['otros']}"
    )


def rafagas(conteos, path=Path("/var/log/nginx/access.log"), *, tipos=None):
    """Cotejar la ronda por segundo y estado. Ante ambigüedad queda el aviso global."""
    from collections import Counter
    from urllib.parse import unquote

    from actividad import direccion_ip

    if sum(n for (_, estado), n in conteos.items() if estado == "404") < 10:
        return []
    inicio, fin = min(conteos)[0], max(conteos)[0]
    if fin - inicio > 90:
        return []
    try:
        with path.open("rb") as f:
            f.seek(max(0, f.seek(0, 2) - 524288))
            if f.tell():
                f.readline(524288)
            datos = f.read(524288)
    except OSError:
        return []
    tiempos = {
        time.strftime("%d/%b/%Y:%H:%M:%S %z", time.localtime(t)): t for t in range(inicio, fin + 1)
    }
    leidos = Counter()
    grupos = {}
    for linea in datos.splitlines():
        m = re.match(
            rb'^(\S+) \S+ \S+ \[([^\]]+)\] "[A-Z]+ ([^ ?"]+)(?:\?[^ "]*)? HTTP/[0-9.]+" ([0-9]{3}) ',
            linea,
        )
        if not m:
            continue
        t = tiempos.get(m[2].decode(errors="replace"))
        if t is None:
            continue
        estado = m[4].decode()
        leidos[t, estado] += 1
        if leidos[t, estado] > conteos.get((t, estado), 0):
            return []
        ip = direccion_ip(m[1].decode(errors="replace"))
        if ip is None:
            return []
        ruta = unquote(m[3].decode(errors="replace"))
        grupos.setdefault(str(ip), []).append((t, estado, ruta))
    if leidos != conteos:
        return []

    resultado = []
    for ip, filas in grupos.items():
        estados = Counter(e for _, e, _ in filas)
        if estados["404"] < 10:
            continue
        rutas = {r for _, _, r in filas}
        fallidas = {r.lower() for _, e, r in filas if e == "404"}
        sensibles = any(
            re.search(r"/(?:[.]env(?:[.][^/]*)?|[.]git(?:/.*)?)$", r.lower()) for r in rutas if r
        )
        segundos = max(f[0] for f in filas) - min(f[0] for f in filas)
        escaneo = len(fallidas) >= 10 and (segundos <= 10 or sensibles)
        titulo = "Posible escaneo automatizado" if escaneo else "Ráfaga HTTP 404"
        correctas = sum(n for e, n in estados.items() if e.startswith("2"))
        otras = len(filas) - correctas - estados["404"] - estados["401"]
        resumen = (
            f"{titulo} · {len(filas)} peticiones en {segundos or '<1'} s · {len(rutas)} rutas"
            f" · 2xx {correctas} · 404 {estados['404']} · 401 {estados['401']}"
        )
        if otras:
            resumen += f" · otras {otras}"
        if sensibles:
            resumen += " · rutas sensibles"
        if correctas and tipos is not None:
            resumen += desglose(filas, tipos)
        resultado.append((ip, resumen))
    return resultado

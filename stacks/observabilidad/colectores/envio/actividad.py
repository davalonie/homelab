"""Contrato cerrado entre el emisor de RustDesk, el receptor y Grafana."""

import ipaddress
import hashlib
import hmac
import json
import os
import re
from statistics import mean

# servicio, componente, categoría, resultado, gravedad, mensaje fijo.
CATALOGO = {}


def grupo(servicio, componente, categoria, filas):
    for codigo, resultado, nivel, mensaje in filas:
        CATALOGO[codigo] = (servicio, componente, categoria, resultado, nivel, mensaje)


grupo(
    "rd_panel",
    "Panel",
    "Acceso",
    [
        ("login", "Correcto", "info", "Acceso correcto"),
        ("credenciales", "Rechazado", "aviso", "Credenciales incorrectas"),
        ("desconocido", "Rechazado", "aviso", "Usuario desconocido"),
        ("sin_clave", "Rechazado", "aviso", "Cuenta sin contraseña local"),
        ("fallo", "Rechazado", "aviso", "Inicio de sesión rechazado"),
        ("limite", "Limitado", "aviso", "Límite de intentos alcanzado"),
        ("token", "Rechazado", "aviso", "Solicitud de API rechazada"),
    ],
)
grupo(
    "rd_admin",
    "Admin",
    "Administración",
    [
        (k, "Registrado", nivel, msg)
        for k, nivel, msg in [
            ("alta", "info", "Usuario creado"),
            ("baja", "aviso", "Usuario eliminado"),
            ("editar", "info", "Usuario modificado"),
            ("clave", "aviso", "Contraseña modificada"),
            ("reset", "aviso", "Contraseña restablecida"),
            ("ajuste", "info", "Configuración modificada"),
            ("grupo", "info", "Cambio de grupo de usuarios"),
            ("equipo", "info", "Cambio de dispositivos"),
            ("agenda", "info", "Cambio en la agenda"),
            ("comando", "info", "Comando de servidor"),
            ("admin", "info", "Otra acción administrativa"),
        ]
    ],
)
grupo(
    "rd_motor",
    "hbbs",
    "Conexión",
    [
        ("clave_invalida", "Rechazado", "aviso", "Autenticación rechazada por clave inválida"),
        ("sin_token", "Rechazado", "aviso", "Conexión rechazada sin token de acceso"),
        (
            "requiere_login",
            "Rechazado",
            "aviso",
            "Conexión rechazada por autenticación obligatoria",
        ),
        ("registro", "Rechazado", "aviso", "Error de registro del dispositivo"),
    ],
)
grupo(
    "rd_motor",
    "hbbr",
    "Relay",
    [
        ("inicio", "Inicio", "info", "Inicio de sesión de relay"),
        ("fin", "Fin", "info", "Fin de sesión de relay"),
    ],
)
for c in ("hbbs", "hbbr", "Panel"):
    grupo(
        "rd_motor",
        c,
        "Servicio",
        [
            (c + "_warn", "Aviso", "aviso", "Advertencia del servicio"),
            (c + "_error", "Fallo", "error", "Error del servicio"),
            (c + "_protocolo", "Fallo", "error", "Error de protocolo"),
        ],
    )
grupo(
    "rd_panel",
    "Panel",
    "Auditoría",
    [
        ("conexiones", "Registrado", "info", "Actividad de conexiones"),
        ("transferencias", "Registrado", "info", "Actividad de transferencias"),
        ("alarmas", "Aviso", "aviso", "Alarma recibida"),
        ("rechazadas", "Rechazado", "aviso", "Auditoría rechazada"),
        ("errores", "Fallo", "error", "Error de auditoría"),
    ],
)
grupo(
    "nginx",
    "Nginx",
    "HTTP",
    [
        ("401_sesion", "Rechazado", "info", "HTTP 401 · GET · consulta de sesión"),
        ("401_aprobaciones", "Rechazado", "info", "HTTP 401 · GET · consulta de aprobaciones"),
        ("401_informacion", "Rechazado", "info", "HTTP 401 · GET · información del servidor"),
        ("401_login", "Rechazado", "aviso", "HTTP 401 · POST · inicio de sesión"),
        ("401", "Rechazado", "aviso", "HTTP 401 · autenticación requerida"),
        ("403", "Rechazado", "aviso", "HTTP 403 · acceso denegado"),
        ("429", "Limitado", "aviso", "HTTP 429 · límite de peticiones"),
        ("500", "Fallo", "error", "HTTP 500 · error interno del servidor"),
        ("502", "Fallo", "error", "HTTP 502 · respuesta no válida del servidor de destino"),
        (
            "502_rechazo",
            "Fallo",
            "error",
            "HTTP 502 · RD Panel rechazó la conexión (111 · Connection refused)",
        ),
        ("503", "Fallo", "error", "HTTP 503 · servicio no disponible"),
        ("504", "Fallo", "error", "HTTP 504 · tiempo de espera del servidor agotado"),
        ("5xx", "Fallo", "error", "HTTP 5xx · error de servidor"),
        ("ausentes", "Aviso", "aviso", "Ráfaga de respuestas HTTP 404"),
    ],
)
grupo(
    "rd_firewall",
    "Firewall",
    "Tráfico",
    [
        ("aviso", "Anomalía", "aviso", "Descartes por encima del nivel habitual"),
        ("alto", "Anomalía", "alto", "Tasa alta de descartes"),
        ("critico", "Anomalía", "critico", "Tasa crítica de descartes"),
        ("normal", "Recuperado", "info", "Descartes dentro del nivel habitual"),
    ],
)
LECTORES = {
    "rd_motor": "Docker",
    "rd_panel": "Panel",
    "rd_admin": "Admin",
    "nginx": "Nginx",
    "rd_firewall": "Firewall",
}
for servicio, componente in LECTORES.items():
    grupo(
        servicio,
        componente,
        "Recogida",
        [
            (servicio + "_caida", "Fallo", "error", "Fallo de lectura"),
            (servicio + "_vuelta", "Recuperado", "info", "Lectura recuperada"),
            (servicio + "_recorte", "Aviso", "aviso", "Registro parcial por límite de lectura"),
        ],
    )


def direccion_ip(origen):
    """Normaliza la dirección sin zona, puerto ni cabeceras reenviadas."""
    try:
        ip = ipaddress.ip_address(origen.strip("[]").split("%")[0])
    except (ValueError, AttributeError):
        return None
    return getattr(ip, "ipv4_mapped", None) or ip


def alias(clave, origen):
    ip = direccion_ip(origen)
    if ip is None:
        return "-"
    return "o-" + hmac.new(clave, ip.packed, hashlib.sha256).hexdigest()[:12]


def validar(eventos, fecha):
    if not isinstance(eventos, list) or len(eventos) > 96:
        raise ValueError()
    for fila in eventos:
        if not isinstance(fila, list) or len(fila) not in (3, 4, 5):
            raise ValueError()
        t, codigo, origen = fila[:3]
        if len(fila) == 5:
            import original

            if codigo == "ausentes":
                if (
                    fila[3] == "-"
                    or not isinstance(fila[4], str)
                    or not re.fullmatch(original.RAFAGA, fila[4])
                ):
                    raise ValueError()
            elif not original.permitido(fila[4]):
                raise ValueError()
        if len(fila) >= 4:
            if len(fila) == 5 and fila[3] == "-":
                if origen != "-":
                    raise ValueError()
            else:
                ip = direccion_ip(fila[3])
                if ip is None or str(ip) != fila[3] or origen == "-":
                    raise ValueError()
        if (
            type(t) != int
            or not (fecha - 540) * 1000 <= t < (fecha + 1) * 1000
            or not isinstance(codigo, str)
            or codigo not in CATALOGO
            or not isinstance(origen, str)
            or not re.fullmatch(r"-|o-[0-9a-f]{12}", origen)
        ):
            raise ValueError()


def incidente(estado, anterior, actual, segundos):
    """Una transición por cambio. Congelar la referencia durante un incidente."""
    if anterior is None or actual is None or actual < anterior or not 45 <= segundos <= 90:
        estado.pop("racha", None)
        estado.pop("normal", None)
        return
    tasa = (actual - anterior) * 60 / segundos
    historia = estado.setdefault("tasas", [])
    limite = max(15, 3 * mean(historia)) if historia else 15
    estado["racha"] = estado.get("racha", 0) + 1 if tasa >= limite else 0
    previo = estado.get("nivel")
    nivel = None
    if tasa >= 200:
        nivel = "critico"
    elif tasa >= 50:
        nivel = "alto"
    elif tasa >= limite and (estado["racha"] >= 2 or previo):
        nivel = "aviso"
    if tasa >= min(limite, 50):
        estado["normal"] = 0
    elif previo:
        estado["normal"] = estado.get("normal", 0) + 1
        if estado["normal"] >= 5:
            nivel = "normal"
    else:
        historia.append(tasa)
        del historia[:-60]
    if nivel and nivel != previo:
        estado["nivel"] = None if nivel == "normal" else nivel
        return nivel, round(tasa)


def transiciones(estado, datos, fecha):
    antes = estado.get("datos", {})
    for k, fila in datos.items():
        previa = antes.get(k)
        if fila is None:
            if k not in antes or previa is not None:
                yield k + "_caida", 0
        elif previa is None:
            if k in antes:
                yield k + "_vuelta", 0
        else:
            if fila.get("truncado", 0) > previa.get("truncado", 0):
                yield k + "_recorte", 0
            if k == "rd_panel":
                for campo in (
                    "conexiones",
                    "transferencias",
                    "alarmas",
                    "rechazadas",
                    "errores",
                    "tokens_fallidos",
                    "limitados",
                ):
                    delta = fila[campo] - previa[campo]
                    if delta > 0:
                        yield (
                            {"tokens_fallidos": "token", "limitados": "limite"}.get(campo, campo),
                            delta,
                        )
            if k == "nginx":
                delta = fila["ausente"] - previa["ausente"]
                if delta >= 10:
                    yield "ausentes", delta
    cambio = incidente(
        estado,
        (antes.get("rd_firewall") or {}).get("descartados"),
        (datos.get("rd_firewall") or {}).get("descartados"),
        fecha - estado.get("t", fecha),
    )
    if cambio:
        yield cambio
    estado.update(datos=datos, t=fecha)


def linea(t, codigo, origen, indice, cifra=0, rafaga=None):
    servicio, comp, categoria, resultado, nivel, msg = CATALOGO[codigo]
    if codigo == "ausentes" and rafaga:
        msg = rafaga
    elif categoria == "Tráfico":
        msg += f" · {cifra} paq/min"
    elif cifra:
        msg += f" · {cifra} en la ronda"
    return (
        f"{t} {servicio} {nivel} {comp} · {categoria} · {resultado} · {origen} · {indice} · {msg}\n"
    )


# Campos recuperados de los motivos de rechazo. Nada de texto libre del cliente.
MOTIVO = {
    "sin_clave": "no_password",
    "clave_invalida": "invalid_key",
    "502_rechazo": "upstream_connection_refused_111",
    "sin_token": "MUST_LOGIN_no_token",
    "requiere_login": "MUST_LOGIN",
    "credenciales": "bad_credentials",
    "desconocido": "unknown_user",
    "limite": "rate_limited",
    "login": "success",
    "alta": "user.create",
    "baja": "user.delete",
    "reset": "user.password_reset",
    "clave": "user.password_change",
}


def ampliar(resumen, codigo, addr, indice, texto=None):
    import original
    from paises import pais

    if not original.permitido(texto):
        texto = original.OCULTO
    motivo = MOTIVO.get(codigo, codigo)
    return f"{resumen.rstrip()} | ip={addr} pais={pais(indice, addr)} motivo={motivo} mensaje_original={texto}\n"


def escribir_detalle(carpeta, lineas, fecha):
    # Limitar también la permanencia en tránsito cuando hay poco tráfico.
    actual = carpeta / "investigacion.log"
    anterior = carpeta / "investigacion.anterior"
    if anterior.exists() and fecha - anterior.stat().st_mtime >= 3600:
        anterior.unlink()
    if actual.exists():
        stat = actual.stat()
        if stat.st_size >= 524288 or fecha // 3600 != int(stat.st_mtime) // 3600:
            os.replace(actual, anterior)
    if lineas:
        with actual.open("a", encoding="utf-8") as salida:
            os.fchmod(salida.fileno(), 0o640)
            salida.writelines(sorted(lineas))


def guardar(base, datos, fecha, lotes):
    carpeta = base / "eventos"
    if not carpeta.is_dir():
        return
    path = base / "estado/actividad.json"
    estado = json.loads(path.read_bytes()) if path.exists() else {}
    lineas = []
    investigar = (base / "investigar").is_file()
    detalle = []
    indice = base / "paises.bin"
    if not isinstance(lotes, list) or len(lotes) > 2:
        raise ValueError()
    rafagas = []
    for envio in lotes:
        if not isinstance(envio, list) or len(envio) != 2:
            raise ValueError()
        marca, eventos = envio
        if type(marca) != int or not fecha - 120 <= marca <= fecha:
            raise ValueError()
        if marca <= estado.get("marca", 0):
            continue
        validar(eventos, fecha)
        for i, fila in enumerate(eventos):
            t, k, o = fila[:3]
            if k == "ausentes":
                # El canal de alias conserva una sola transición por ronda.
                if investigar and len(fila) == 5:
                    import original

                    resumen = linea(t, k, o, i, rafaga=fila[4])
                    rafagas.append(ampliar(resumen, k, fila[3], indice, original.SIN_TEXTO))
                continue
            resumen = linea(t, k, o, i)
            lineas.append(resumen)
            if investigar:
                detalle.append(
                    ampliar(
                        resumen,
                        k,
                        fila[3] if len(fila) >= 4 else "-",
                        indice,
                        fila[4] if len(fila) == 5 else None,
                    )
                )
        estado["marca"] = marca
    for i, (k, n) in enumerate(transiciones(estado, datos, fecha)):
        resumen = linea(fecha * 1000, k, "-", i + 100, n)
        lineas.append(resumen)
        if investigar:
            import original

            if k != "ausentes" or not rafagas:
                detalle.append(ampliar(resumen, k, "-", indice, original.SIN_TEXTO))
    detalle.extend(rafagas)
    if lineas:
        f = carpeta / "actividad.log"
        if f.exists() and f.stat().st_size >= 524288:
            os.replace(f, carpeta / "actividad.anterior")
        with f.open("a", encoding="utf-8") as salida:
            os.fchmod(salida.fileno(), 0o640)
            salida.writelines(sorted(lineas))
    escribir_detalle(carpeta, detalle, fecha)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(estado))
    tmp.replace(path)

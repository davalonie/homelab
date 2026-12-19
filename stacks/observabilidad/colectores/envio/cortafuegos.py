"""Lector de solo contadores. Sin direcciones ni contenido de las reglas en la salida."""

import json
import os
import re
import subprocess
import time
from pathlib import Path


def leer(reglas, config):
    nombres = {
        ("tcp", tuple(config["tcp"])): "tcp",
        ("udp", config["udp"]): "udp",
        ("tcp", 80): "web",
        ("tcp", 443): "tls",
    }
    salida = {}
    for item in reglas["nftables"]:
        regla = item.get("rule", {})
        if regla.get("chain") != config["cadena"]:
            continue
        if not any("accept" in e or "drop" in e for e in regla["expr"]):
            continue
        clave = None
        n = None
        for e in regla["expr"]:
            m = e.get("match", {})
            p = m.get("left", {}).get("payload", {}) if isinstance(m.get("left"), dict) else {}
            if p.get("field") == "dport":
                puerto = m["right"]
                if isinstance(puerto, dict):
                    puerto = tuple(puerto.get("range", []))
                clave = nombres.get((p["protocol"], puerto))
            if "counter" in e:
                n = e["counter"]["packets"]
            if "drop" in e:
                clave = "descartados"
        if n is not None and clave:
            if clave in salida:
                raise ValueError()
            salida[clave] = n
    if set(salida) != set(nombres.values()) | {"descartados"}:
        raise ValueError()
    return salida


if __name__ == "__main__":
    path = Path("/run/homelab-contadores")
    config = json.loads(Path("/etc/homelab-envio/contadores.json").read_bytes())
    if not re.fullmatch(r"[a-zA-Z0-9_]+", config["tabla"]):
        raise ValueError()
    raw = subprocess.check_output(
        ["/usr/sbin/nft", "-j", "list", "table", "inet", config["tabla"]],
        stderr=subprocess.DEVNULL,
        timeout=3,
    )
    (path / "temporal").write_text(json.dumps([int(time.time()), leer(json.loads(raw), config)]))
    os.replace(path / "temporal", path / "cifras")

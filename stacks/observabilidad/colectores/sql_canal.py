"""Recoge exclusivamente dos filas numéricas y publica una instantánea privada."""

import re
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import puente

GROUPS = (
    ("user_sessions", "requests", "blocked_requests", "long_requests", "uptime_seconds"),
    (
        "connections",
        "data_bytes",
        "tempdb_used_bytes",
        "log_bytes",
        "log_used_bytes",
        "reads_total",
        "writes_total",
        "read_stall_seconds_total",
        "write_stall_seconds_total",
    ),
)
PREFIX = "homelab_docker_mssql_"


def parse(data):
    if len(data) > 768 or not re.fullmatch(rb"[0-9.|X\r\n]+", data):
        raise ValueError("Formato SQL")
    result = {}
    for fields, row in zip(GROUPS, data.decode("ascii").splitlines(), strict=True):
        if row == "X":
            continue
        for key, value in zip(fields, row.split("|"), strict=True):
            decimal = key.endswith("_stall_seconds_total")
            if not re.fullmatch(r"[0-9]{0,20}\.[0-9]{1,9}" if decimal else r"[0-9]{1,20}", value):
                raise ValueError("Valor SQL")
            result[key] = float(value) if decimal else int(value)
    if result.get("log_used_bytes", 0) > result.get("log_bytes", 0):
        raise ValueError("Tamaño del registro")
    return result


def render(values, now):
    lines = []
    for key, value in {**values, "timestamp_seconds": now}.items():
        name = PREFIX + key
        kind = "counter" if key.endswith("_total") else "gauge"
        lines.extend([f"# TYPE {name} {kind}", f"{name} {value}"])
    return "\n".join(lines) + "\n"


def main():
    config = puente.cargar("sql")
    try:
        values = parse(puente.ejecutar_lxc(config["origen"], (BASE / "sql_local.py").read_text(), "-"))
        stamp = int(time.time())
    except (ValueError, OSError, subprocess.SubprocessError):
        values, stamp = {}, 0
    print("Indicadores", len(values), flush=True)
    if sys.argv[1:] == ["--comprobar"]:
        pass
    elif len(sys.argv) == 1:
        puente.ejecutar_lxc(config["destino"], render(values, stamp), "-c", puente.PUBLICAR, "mssql")
    else:
        raise ValueError("Argumentos")
    return int(len(values) != 14)


if __name__ == "__main__":
    sys.exit(main())

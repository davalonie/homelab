"""Índice local de IPtoASN. Solo la preparación lee los dos TSV comprimidos."""

import gzip
import ipaddress
import os
import re
import sys
import tempfile
from pathlib import Path

# Cada rango ocupa 16 bytes de inicio, 16 de fin y 2 de país.
# IPv4 usa el espacio de direcciones IPv4 mapeadas en IPv6.
TAM = 34


def clave(ip):
    return b"\0" * 10 + b"\xff\xff" + ip.packed if ip.version == 4 else ip.packed


def preparar(origenes, destino):
    # Dos índices contiguos. El encabezado indica el número de rangos IPv4.
    with tempfile.NamedTemporaryFile(dir=destino.parent, delete=False) as f:
        try:
            f.write(bytes(8))
            for version, origen in zip((4, 6), origenes, strict=True):
                ultimo = None
                n = 0
                with gzip.open(origen, "rt", encoding="ascii") as datos:
                    for fila in datos:
                        a, b, codigo = fila.rstrip().split("\t")
                        if codigo in ("None", "Unknown"):
                            continue
                        inicio, fin = ipaddress.ip_address(a), ipaddress.ip_address(b)
                        if (
                            inicio.version != version
                            or fin.version != version
                            or inicio > fin
                            or (ultimo is not None and inicio <= ultimo)
                            or not re.fullmatch("[A-Z]{2}", codigo)
                        ):
                            raise ValueError(f"Rango IPv{version} incorrecto tras {n} registros")
                        f.write(clave(inicio) + clave(fin) + codigo.encode("ascii"))
                        n += 1
                        ultimo = fin
                if not n:
                    raise ValueError("Índice vacío")
                if version == 4:
                    f.seek(0)
                    f.write(n.to_bytes(8, "big"))
                    f.seek(0, 2)
            f.flush()
            os.replace(f.name, destino)
        finally:
            Path(f.name).unlink(missing_ok=True)


def pais(indice, addr):
    if addr == "-":
        return "-"
    ip = ipaddress.ip_address(addr)
    if not ip.is_global or ip.is_multicast:
        return "LOCAL" if ip.is_private else "-"
    objetivo = clave(ip)
    try:
        with indice.open("rb") as f:
            n4 = int.from_bytes(f.read(8), "big")
            n = (os.fstat(f.fileno()).st_size - 8) // TAM
            if not 0 < n4 < n:
                return "-"
            i, j = (0, n4) if ip.version == 4 else (n4, n)
            while i < j:
                k = (i + j) // 2
                f.seek(8 + k * TAM)
                fila = f.read(TAM)
                if objetivo < fila[:16]:
                    j = k
                elif objetivo > fila[16:32]:
                    i = k + 1
                else:
                    return (
                        fila[32:].decode("ascii") if re.fullmatch(b"[A-Z]{2}", fila[32:]) else "-"
                    )
    except OSError:
        pass
    return "-"


if __name__ == "__main__":
    preparar(sys.argv[1:3], Path(sys.argv[3]))

#!/usr/bin/env python3
"""Guarda y repone los atributos extendidos de OpenCloud, que Kopia no conserva.

Uso: atributos.py guardar CARPETA ARCHIVO.jsonl
     atributos.py poner   CARPETA ARCHIVO.jsonl
"""
import base64, json, os, sys


def rutas(raiz):
    yield raiz
    for d, carpetas, archivos in os.walk(raiz):
        for n in carpetas + archivos:
            yield os.path.join(d, n)


def guardar(raiz, destino):
    n = 0
    with open(destino + ".tmp", "w", opener=lambda p, f: os.open(p, f, 0o600)) as salida:
        for p in rutas(raiz):
            if os.path.islink(p):
                continue
            try:
                x = {k: base64.b64encode(os.getxattr(p, k)).decode() for k in os.listxattr(p) if k.startswith("user.")}
            except FileNotFoundError:  # borrado mientras se recorría
                continue
            if x:
                salida.write(json.dumps([os.path.relpath(p, raiz), x]) + "\n")
                n += 1
    os.replace(destino + ".tmp", destino)
    print(f"guardados los atributos de {n} elementos")


def poner(raiz, origen):
    n = faltan = 0
    with open(origen) as entrada:
        for linea in entrada:
            relativa, x = json.loads(linea)
            p = os.path.normpath(os.path.join(raiz, relativa))
            if not os.path.lexists(p):
                faltan += 1
                continue
            for k, v in x.items():
                os.setxattr(p, k, base64.b64decode(v))
            n += 1
    print(f"repuestos los atributos de {n} elementos, {faltan} ya no están")


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in ("guardar", "poner") or not os.path.isdir(sys.argv[2]):
        sys.exit(__doc__)
    {"guardar": guardar, "poner": poner}[sys.argv[1]](sys.argv[2], sys.argv[3])

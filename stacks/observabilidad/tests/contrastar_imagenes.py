#!/usr/bin/env python3
"""Coteja un CSV de Git con lecturas privadas de imagenes.py, sin conexión."""

import argparse
import csv
import json
import sys
from pathlib import Path


def comparar(real, plantillas):
    clave = (real["proyecto"], real["servicio"])
    candidatos = [p for p in plantillas if clave == (p["proyecto"], p["servicio"])]
    if not any(clave):
        # Un contenedor independiente puede usar una imagen declarada en Compose.
        # Una coincidencia de imagen no acredita que el despliegue use ese proyecto.
        candidatos = [p for p in plantillas if coincide(real, p)]
    if len(candidatos) > 1:
        return "ambiguo", {}
    if not candidatos:
        return "sin correspondencia", {}
    (p,) = candidatos
    if p["origen"] == "base de construcción local":
        return "construcción local", p
    if coincide(real, p):
        return "digest coincidente", p
    # El motor puede listar un manifiesto de plataforma y Git un índice multiarch.
    return "pendiente de verificar", p


def coincide(real, plantilla):
    return bool(plantilla["digest"]) and (
        plantilla["imagen"] + "@" + plantilla["digest"] in real["referencias"]
    )


def escribir(plantillas, archivos, destino):
    campos = (
        "motor",
        "fecha",
        "proyecto",
        "servicio",
        "replica",
        "estado",
        "salud",
        "referencia",
        "version_oci",
        "plataforma",
        "creada_imagen",
        "creado_contenedor",
        "inicio",
        "reinicios",
        "imagen_id",
        "referencias",
        "plantilla",
        "etiqueta_git",
        "digest_git",
        "comparación",
    )
    salida = csv.DictWriter(destino, fieldnames=campos, extrasaction="ignore")
    salida.writeheader()
    for archivo in archivos:
        lote = json.loads(archivo.read_text())
        for fila in lote["contenedores"]:
            estado, plantilla = comparar(fila, plantillas)
            datos = dict(
                fila,
                fecha=lote["fecha"],
                motor=archivo.stem,
                referencias=" | ".join(fila["referencias"]),
                plantilla=plantilla.get("plantilla", ""),
                etiqueta_git=plantilla.get("etiqueta", ""),
                digest_git=plantilla.get("digest", ""),
                comparación=estado,
            )
            # Evitar interpretar las etiquetas de terceros como fórmulas.
            salida.writerow(
                {
                    k: "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
                    for k, v in datos.items()
                }
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("declarado", type=Path)
    parser.add_argument("lecturas", type=Path, nargs="+")
    args = parser.parse_args()
    with args.declarado.open(newline="") as stream:
        escribir(list(csv.DictReader(stream)), args.lecturas, sys.stdout)

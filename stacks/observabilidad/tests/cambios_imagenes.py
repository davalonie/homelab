"""Compara dos directorios privados con un JSON de imagenes.py por motor."""

import argparse
import json
import re
from datetime import datetime
from pathlib import Path


def indexar(lote):
    filas = {}
    for fila in lote["contenedores"]:
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", fila["imagen_id"]):
            raise ValueError("Identidad de imagen inválida")
        creada = fila["creado_contenedor"]
        if not creada or not fila["plataforma"]:
            raise ValueError("Falta la fecha de creación o plataforma")
        servicio = (fila["proyecto"], fila["servicio"], fila["replica"])
        # Un contenedor independiente o una tarea carecen de identidad de servicio estable.
        # Conservar la precisión original de Docker, incluidos los nanosegundos.
        clave = ("compose", *servicio) if all(servicio) and not fila["puntual"] else ("instancia", creada)
        if clave in filas:
            raise ValueError("Dos contenedores comparten clave, revisar antes de comparar")
        filas[clave] = fila
    return filas


def comparar(antes, despues):
    fechas = [datetime.fromisoformat(x["fecha"].replace("Z", "+00:00")) for x in (antes, despues)]
    if not all(t.tzinfo for t in fechas) or fechas[0] >= fechas[1]:
        raise ValueError("Se necesitan dos capturas ordenadas con zona horaria")
    previo, actual = indexar(antes), indexar(despues)
    conocidas = {(r["imagen_id"], r["plataforma"]) for r in previo.values()}
    cambios = []
    for clave in sorted(previo.keys() | actual.keys()):
        a, b = previo.get(clave), actual.get(clave)
        evento = {"clave": clave}
        if a is None:
            evento.update(
                cambio="alta",
                imagen_observada_antes=(b["imagen_id"], b["plataforma"]) in conocidas,
                estado=b["estado"],
            )
        elif b is None:
            evento.update(cambio="ausencia", estado_anterior=a["estado"])
        else:
            if a["plataforma"] != b["plataforma"]:
                evento["cambio"] = "otra plataforma"
            elif a["imagen_id"] != b["imagen_id"]:
                evento["cambio"] = "otra imagen"
            elif a["creado_contenedor"] != b["creado_contenedor"]:
                evento["cambio"] = "recreación con la misma imagen"
            elif a["inicio"] != b["inicio"]:
                evento["cambio"] = "nuevo arranque observado"
            if a["estado"] != b["estado"]:
                evento.update(estado_anterior=a["estado"], estado=b["estado"])
                evento.setdefault("cambio", "estado")
            if "cambio" not in evento:
                continue
        cambios.append(evento)
    return {"desde": antes["fecha"], "hasta": despues["fecha"], "cambios": cambios}


def informe(origen, destino):
    def motores(carpeta):
        return {p.stem: p for p in carpeta.glob("*.json")}

    a, b = motores(origen), motores(destino)
    if not a or a.keys() != b.keys():
        raise ValueError("Se requiere el mismo conjunto de motores en ambas capturas")
    return {
        motor: comparar(json.loads(a[motor].read_text()), json.loads(b[motor].read_text()))
        for motor in sorted(a)
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("antes", type=Path)
    parser.add_argument("despues", type=Path)
    args = parser.parse_args()
    print(json.dumps(informe(args.antes, args.despues), ensure_ascii=False, indent=2))

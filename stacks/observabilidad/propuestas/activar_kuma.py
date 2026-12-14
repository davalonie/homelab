#!/usr/bin/env python3
"""Genera copias revisables de Disponibilidad y Resumen, fuera del provisioning."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
FUENTES = BASE / "grafana/dashboards"
KUMA = BASE / "opcionales/kuma.json"
RUTA = "/d/homelab-kuma/vista"


def compilar(resumen, kuma):
    """Conserva las variables, los enlaces y los ID de todos los paneles existentes."""
    if resumen["uid"] != "homelab-resumen" or kuma["uid"] != "homelab-kuma":
        raise ValueError("Revisa los UID de las fuentes")
    resultado = deepcopy(resumen)
    originales = resultado["panels"]
    filas = [i for i, p in enumerate(originales) if p["type"] == "row"]
    posicion = filas[1]
    y = originales[posicion]["gridPos"]["y"]
    bloque = [dict(id=100, type="row", title="Disponibilidad · Kuma", collapsed=False,
                   panels=[], gridPos=dict(x=0, y=y, w=24, h=1))]
    paneles = {p["id"]: p for p in kuma["panels"]}
    # La barra de variables de Resumen ocupa una línea adicional en un portátil.
    cronologia = paneles[5]["gridPos"]
    diferencia = cronologia["h"] - 11
    for pid in (1, 2, 3, 4, 9, 5, 10, 11, 12, 13):
        nuevo = deepcopy(paneles[pid])
        nuevo["id"] += 100
        if nuevo["gridPos"]["y"] > cronologia["y"]:
            nuevo["gridPos"]["y"] -= diferencia
        nuevo["gridPos"]["y"] += y + 1
        for target in nuevo["targets"]:
            # El Resumen siempre representa el conjunto, sin un selector local adicional.
            target["expr"] = target["expr"].replace(',servicio=~"${servicio:regex}"', '')
            if "${servicio" in target["expr"]:
                raise ValueError("El selector de Kuma cambió. Revisa el filtro del Resumen")
        if pid == 5:
            nuevo["gridPos"]["h"] = 11
            nuevo["fieldConfig"]["defaults"]["links"] = [{
                "title": "Abrir servicio",
                "url": RUTA + "?from=${__from}&to=${__to}&var-servicio=${__field.labels.servicio}",
            }]
        bloque.append(nuevo)
    if {p["id"] for p in originales} & {p["id"] for p in bloque}:
        raise ValueError("Conflicto de ID con el bloque de disponibilidad")
    alto = max(p["gridPos"]["y"] + p["gridPos"]["h"] for p in bloque) - y
    for p in originales[posicion:]:
        p["gridPos"]["y"] += alto
    originales[posicion:posicion] = bloque
    resultado["links"].insert(1, dict(type="link", title="Sondas", url=RUTA,
                                      keepTime=True, includeVars=False,
                                      targetBlank=False, icon="dashboard"))
    return resultado


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--salida", required=True, type=Path, help="Directorio de preparación")
    destino = parser.parse_args().salida.resolve()
    if any(destino == ruta or ruta in destino.parents for ruta in (FUENTES, KUMA.parent)):
        parser.error("Usa un directorio distinto de las fuentes y del provisioning")
    resumen = json.loads((FUENTES / "resumen.json").read_text())
    kuma = json.loads(KUMA.read_text())
    resultado = compilar(resumen, kuma)
    destino.mkdir(parents=True, exist_ok=True)
    for nombre, contenido in (("kuma", kuma), ("resumen", resultado)):
        ruta = destino / f"{nombre}.json"
        if ruta.is_symlink():
            parser.error("El destino no puede ser un enlace simbólico")
        ruta.write_text(json.dumps(contenido, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()

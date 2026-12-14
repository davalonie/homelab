"""Construye un enlace de panel de Grafana a Explore para un alias configurado."""
import argparse
import json
from urllib.parse import quote

from servicios import SERVICIOS


def enlace(servicio):
    if servicio not in SERVICIOS:
        raise ValueError
    uid = "homelab-loki"
    panel = {
        "datasource": uid,
        "queries": [{"refId": "A", "datasource": {"type": "loki", "uid": uid},
                     "expr": '{aplicacion="' + servicio + '"}', "queryType": "range"}],
        "range": {"from": "${__from}", "to": "${__to}"},
    }
    parametros = quote(json.dumps({"logs": panel}, separators=(",", ":")), safe="${}")
    return {"title": "Registros · " + servicio, "targetBlank": True,
            "url": "/explore?schemaVersion=1&panes=" + parametros}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("servicio", choices=SERVICIOS)
    print(json.dumps(enlace(parser.parse_args().servicio), ensure_ascii=False))

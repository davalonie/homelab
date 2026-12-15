"""Genera 10 a partir de la plantilla de SQL Exporter para el canal privado de Docker."""

import json
from pathlib import Path


def build():
    view = json.loads((Path(__file__).resolve().parents[1] / "opcionales/sql.json").read_bytes())
    view["description"] = (
        "SQL Server de uso propio. Actividad de toda la instancia y E/S de la base seleccionada en el lector local."
    )
    stamp = 'homelab_docker_mssql_timestamp_seconds{job="docker-local"}'
    age = f"(time() - {stamp})"
    source = f'(up{{job="docker-local"}} * on(job,instance) ({age} >= bool 0) * on(job,instance) ({age} < bool 150))'
    for panel in view["panels"]:
        if panel["id"] == 7:
            panel["title"] = "Recogida de SQL Server"
        if panel["id"] in (1, 7):
            panel["description"] = (
                "Completa si llegan los 14 indicadores. Parcial si solo responde un procedimiento. "
                "Sin métricas si ninguno devuelve valores. Fallida si falla el canal o la lectura, o si pasan 150 s sin actualizar. "
                "Sin fuente si no se recibe la marca de tiempo. Contrasta el estado del motor en Disponibilidad."
            )
        for target in panel.get("targets", []):
            expr = target["expr"].replace('up{job="mssql"}', source)
            target["expr"] = expr.replace('job="mssql"', 'job="docker-local"').replace(
                "homelab_mssql_", "homelab_docker_mssql_"
            )
    return view


if __name__ == "__main__":
    print(json.dumps(build(), indent=2, ensure_ascii=False))

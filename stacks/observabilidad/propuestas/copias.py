"""Convierte un informe agregado del planificador a formato textfile de Node Exporter."""
import json
import sys
import time


SERVICIOS = {"pve", "sqlserver", "immich", "overleaf", "vaultwarden", "musica",
             "rustdesk", "authentik", "media", "observabilidad"}
CAMPOS = {"captura", "activa", "fin", "duracion", "bytes", "salida", "integridad",
          "exito_anterior", "restauracion_probada", "retencion_dias"}


AYUDA = {
    "report_timestamp_seconds": "Instante de la consulta al planificador.",
    "schedule_enabled": "Tarea habilitada (1) o deshabilitada (0).",
    "retention_seconds": "Retención prevista en la política.",
    "restore_test_timestamp_seconds": "Último ensayo de restauración correcto.",
    "attempt_timestamp_seconds": "Fin del último intento.",
    "duration_seconds": "Duración del último intento.",
    "size_bytes": "Tamaño del último intento según el planificador.",
    "success_timestamp_seconds": "Fin de la última copia con integridad verificada.",
    "verified_success": "Último intento verificado (1) o fallido (0).",
}


def generar(servicio, datos, ahora):
    if servicio not in SERVICIOS or not isinstance(datos, dict) or datos.keys() - CAMPOS:
        raise ValueError
    if not all(type(v) is int and 0 <= v < 2**53 for v in datos.values()):
        raise ValueError
    captura = datos["captura"]
    if not 0 < captura <= ahora or datos["activa"] > 1:
        raise ValueError
    muestras = {"report_timestamp_seconds": captura, "schedule_enabled": datos["activa"]}
    if "retencion_dias" in datos:
        muestras["retention_seconds"] = datos["retencion_dias"] * 86400
    if "restauracion_probada" in datos:
        if not 0 < datos["restauracion_probada"] <= captura:
            raise ValueError
        muestras["restore_test_timestamp_seconds"] = datos["restauracion_probada"]
    if datos.keys() & {"fin", "duracion", "bytes", "salida", "integridad", "exito_anterior"}:
        fin = datos["fin"]
        if not 0 < fin <= captura or datos.get("integridad", 0) > 1:
            raise ValueError
        muestras["attempt_timestamp_seconds"] = fin
        if "duracion" in datos:
            muestras["duration_seconds"] = datos["duracion"]
        if "bytes" in datos:
            muestras["size_bytes"] = datos["bytes"]
        if "exito_anterior" in datos:
            if not 0 < datos["exito_anterior"] < fin:
                raise ValueError
            muestras["success_timestamp_seconds"] = datos["exito_anterior"]
        if datos["salida"] != 0 or datos.get("integridad") == 0:
            muestras["verified_success"] = 0
        elif datos.get("integridad") == 1:
            muestras["verified_success"] = 1
            muestras["success_timestamp_seconds"] = fin
    return "".join(f'# HELP homelab_backup_{k} {AYUDA[k]}\n'
                   f'# TYPE homelab_backup_{k} gauge\n'
                   f'homelab_backup_{k}{{servicio="{servicio}"}} {v}\n'
                   for k, v in muestras.items())


if __name__ == "__main__":
    try:
        if len(sys.argv) != 2:
            raise ValueError
        print(generar(sys.argv[1], json.load(sys.stdin), int(time.time())), end="")
    except (ValueError, KeyError):
        sys.exit("Informe incompleto o inválido. No se generaron métricas.")

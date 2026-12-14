"""Prepara los dos archivos de una integración privada con Kuma 2 y Prometheus 3."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sqlite3

MOD = 2147483647


def destino(row):
    # hashmod de Prometheus. Solo para distinguir destinos, nunca como cifrado.
    value = ";".join(row[key] for key in ("monitor_url", "monitor_hostname", "monitor_port"))
    digest = hashlib.md5(value.encode(), usedforsecurity=False).digest()
    return int.from_bytes(digest[8:], "big") % MOD


def monitores(db, rows, aliases):
    current = {}
    for row in rows:
        key = row["monitor_id"]
        result = db.execute("SELECT url,hostname,port,active,type FROM monitor WHERE id=?", (key,)).fetchone()
        if not result or not result[3] or result[4] != row["monitor_type"]:
            continue
        if not all(row["monitor_"+k] == str(v) if v is not None else row["monitor_"+k] in ("", "null", "undefined")
                   for k, v in zip(("url", "hostname", "port"), result)):
            continue
        if key in current:
            raise ValueError("Más de una serie vigente para el mismo monitor")
        current[key] = row
    if set(current) != set(aliases) or len(set(aliases.values())) != len(current) or not current:
        raise ValueError("Revisar catálogo de alias, estado de monitores y series vigentes")
    return current


def trabajo(current, aliases):
    rules = [
        dict(source_labels=["__name__"], regex="monitor_(status|response_time|cert_days_remaining|cert_is_valid)", action="keep"),
        dict(source_labels=["monitor_url", "monitor_hostname", "monitor_port"],
             action="hashmod", modulus=MOD, target_label="__tmp_destino"),
        dict(target_label="servicio", replacement="pendiente"),
    ]
    for key, row in current.items():
        name = aliases[key]
        if not key.isdigit() or not re.fullmatch(r"[a-zA-Z0-9 ._-]{1,36}", name) or name == "pendiente":
            raise ValueError("Identificador o alias no válido")
        rules.append(dict(source_labels=["monitor_id", "__tmp_destino"],
                          regex=f"{key};{destino(row)}", target_label="servicio", replacement=name))
    rules.extend([dict(source_labels=["servicio"], regex="pendiente", action="drop"),
                  dict(action="labelkeep", regex="__name__|job|instance|servicio")])
    job = dict(job_name="kuma", scrape_interval="60s", scrape_timeout="8s",
               basic_auth=dict(username="", password_file="/run/secrets/kuma_metrics"),
               static_configs=[dict(targets=["uptime-kuma:3001"])], metric_relabel_configs=rules)
    return json.dumps(dict(scrape_configs=[job]), indent=2)+"\n"


def compose(text):
    if 'kuma_scrape' in text or 'scrape_config_files:' in text:
        raise ValueError("La fuente ya existe o hay otros archivos externos")
    for marker, lines in [
        ("    configs:\n      - source: prometheus", "    secrets: [kuma_metrics, kuma_scrape]\n"),
        ("  pve_token:\n    file:", "  kuma_metrics:\n    file: ./secrets/kuma_metrics\n  kuma_scrape:\n    file: ./secrets/kuma_scrape\n"),
        ("      scrape_configs:\n", "      scrape_config_files: [/run/secrets/kuma_scrape]\n"),
    ]:
        if text.count(marker) != 1:
            raise ValueError("Compose diferente, revisar integración")
        text = text.replace(marker, lines+marker)
    return text


def leer():
    import base64
    import ipaddress
    import subprocess
    import urllib.request as u
    def cmd(*args):
        return subprocess.check_output(args, text=True).strip()
    def inspect(fmt):
        return cmd("docker", "inspect", "-f", fmt, cmd("docker", "compose", "ps", "-q", "uptime-kuma"))
    ip = ipaddress.ip_address(inspect("{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"))
    if not ip.is_private:
        raise ValueError("Se requiere la red privada de Compose")

    class Directo(u.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    secret = Path("secrets/kuma_metrics").read_bytes().strip()
    req = u.Request(f"http://{ip}:3001/metrics", headers={
        "Authorization": "Basic "+base64.b64encode(b":"+secret).decode()})
    with u.build_opener(u.ProxyHandler({}), Directo).open(req, timeout=8) as response:
        lines = response.read().decode().splitlines()
    rows = []
    for line in lines:
        if line.startswith("monitor_status{"):
            if "\\" in line:
                raise ValueError("Etiqueta escapada, revisar analizador")
            row = dict(re.findall(r'(\w+)="([^"]*)"', line))
            row['estado'] = int(line.rsplit(None, 1)[-1])
            rows.append(row)
    directory = inspect('{{range .Mounts}}{{if eq .Destination "/app/data"}}{{.Source}}{{end}}{{end}}')
    db = sqlite3.connect(Path(directory, "kuma.db").as_uri()+"?mode=ro", uri=True)
    db.execute("PRAGMA query_only=ON")
    return db, rows


def contrastar(current, aliases, data):
    expected = {aliases[key]: row['estado'] for key, row in current.items()}
    if not expected or any(n not in (0, 1, 2, 3) for n in expected.values()):
        raise ValueError('Revisar estados nativos')
    observed = {}
    counts = {}
    for serie in data:
        labels = serie['metric']
        if set(labels) != {'__name__', 'servicio', 'job', 'instance'} or labels['job'] != 'kuma':
            raise ValueError('Revisar la lista de etiquetas permitidas')
        name = labels['__name__']
        service = labels['servicio']
        if service not in expected or name not in (
                'monitor_status', 'monitor_response_time', 'monitor_cert_days_remaining', 'monitor_cert_is_valid'):
            raise ValueError('Familia o alias sin autorización')
        counts[name] = counts.get(name, 0) + 1
        if name == 'monitor_status':
            observed[service] = float(serie['value'][1])
    if expected != observed or len(observed) != counts.get('monitor_status'):
        raise ValueError('Diferencias con Kuma. Repetir tras la próxima recogida y revisar los destinos')
    return counts


def verificar(current, aliases):
    from urllib.parse import urlencode
    from urllib.request import build_opener, ProxyHandler
    expr = ('{job="kuma",__name__=~"monitor_.*"} and on(job,instance) '
            '((up{job="kuma"} == 1) and (time()-timestamp(up{job="kuma"}) < 150))')
    url = 'http://127.0.0.1:9090/api/v1/query?' + urlencode(dict(query=expr,timeout='5s'))
    with build_opener(ProxyHandler({})).open(url, timeout=8) as response:
        data = json.load(response)
    if data['status'] != 'success' or data.get('warnings'):
        raise ValueError('Consulta incompleta')
    return contrastar(current, aliases, data['data']['result'])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--alias", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--salida", type=Path)
    mode.add_argument("--verificar", action="store_true")
    opts = parser.parse_args()
    aliases = json.loads(opts.alias.read_text())
    current = monitores(*leer(), aliases)
    if opts.verificar:
        print(verificar(current, aliases))
        raise SystemExit(0)
    job = trabajo(current, aliases)
    config = compose(Path("compose.yaml").read_text())
    opts.salida.mkdir(mode=0o700, parents=True, exist_ok=False)
    (opts.salida/"kuma_scrape").write_text(job)
    (opts.salida/"compose.yaml").write_text(config)

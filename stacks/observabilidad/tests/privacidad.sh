#!/usr/bin/env bash
# Se analiza solo lo publicable. No se copian secretos locales ignorados.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
git ls-files -co --exclude-standard -z | tar --null -T - -cf - | tar -xf - -C "$tmp"
gitleaks git --log-opts="--all" --redact --no-banner .
gitleaks dir --redact --no-banner "$tmp"
python3 -B - "$tmp" <<'PY'
import ipaddress
import re
import sys
from pathlib import Path
from urllib.parse import unquote

raiz = Path(sys.argv[1])
permitidas = [ipaddress.ip_network(v) for v in (
    '0.0.0.0/32','127.0.0.0/8','192.0.2.0/24','198.51.100.0/24','203.0.113.0/24','1.1.1.1/32','8.8.8.8/32')]
for f in raiz.rglob('*'):
    if not f.is_file() or f.suffix=='.png':
        continue
    contenido = f.read_text()
    for v in re.findall(r'(?<![.\w])(?:\d{1,3}\.){3}\d{1,3}(?![.\w])', contenido):
        assert any(ipaddress.ip_address(v) in red for red in permitidas), f.relative_to(raiz)
    assert not re.search(r'[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}',contenido), f.relative_to(raiz)
    if f.suffix=='.md' and 'observabilidad' in f.parts:
        for destino in re.findall(r'\]\(([^ )]+)\)',contenido):
            if destino.startswith(('https:','http:','#','/')):
                continue
            assert (f.parent/unquote(destino.split('#')[0])).exists(), (f.name,destino)
print('IPv4, correos y enlaces locales revisados. Revisar también capturas y nombres manualmente.')
PY

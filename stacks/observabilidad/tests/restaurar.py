"""Restauración aislada de una exportación. Sin red, usuarios ni rutas del servidor."""
import argparse
import gzip
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlencode
from datetime import datetime, timezone
from energia import LAB, STACK


def restore(src, save=None):
    raw = src.read_bytes()
    if hashlib.sha256(raw).hexdigest() != (src.parent/'SHA256SUMS').read_text().split()[0]:
        raise ValueError('SHA-256 incorrecto')
    data = json.loads(gzip.decompress(raw))
    lines = []
    queries = []
    for key in ('package', 'dram'):
        family = 'node_rapl_'+key+'_joules_total'
        labels = '{job="node",host="proxmox",path="/sys/class/powercap/intel-rapl:0'+(':2' if key=='dram' else '')+'"}'
        for stamp, value in data[key]:
            lines.append((stamp, f'{family}{labels} {float(value)!r} {stamp:.3f}\n'))
        queries.append('query '+urlencode(dict(time=data['end'],query=family+'[101d]')))
    image, = [l.split()[1] for l in (STACK/'compose.yaml').read_text().splitlines()
              if l.strip().startswith('image: prom/prometheus:')]
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        om = path/'rapl.om'
        config = path/'rapl.yml'
        config.write_text('storage:\n  tsdb:\n    retention:\n      time: 120d\n')
        with om.open('w') as stream:
            stream.writelines(s for _,s in sorted(lines))
            stream.write('# EOF\n')
        if save:
            with save.open('xb') as f:
                f.write(om.read_bytes())
        om.chmod(0o644)
        config.chmod(0o644)
        result = subprocess.run(['docker','run','--rm','--network=none','-i','--volume','/prometheus',
            '-v',f'{om}:/tmp/rapl.om:ro','-v',f'{config}:/tmp/rapl.yml:ro','--entrypoint','/bin/sh',
            image,'-ec',LAB],input='\n'.join(queries)+'\n',text=True,stdout=subprocess.PIPE,check=True)
    for k,line in zip(('package','dram'),result.stdout.splitlines(),strict=True):
        series, = json.loads(line)['data']['result']
        expected = [(t,float(v)) for t,v in data[k]]
        actual = [(t,float(v)) for t,v in series['values']]
        if expected != actual:
            raise ValueError(f'{k}: {len(actual)}/{len(expected)} muestras. Revisar valores y fechas')
        print(k,len(actual),'muestras exactas',*[datetime.fromtimestamp(actual[i][0],timezone.utc).isoformat()
                                                 for i in [0,-1]])


if __name__ == '__main__':
    import os
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archivo', type=Path)
    parser.add_argument('--guardar-om',type=Path)
    args = parser.parse_args()
    restore(args.archivo,args.guardar_om)

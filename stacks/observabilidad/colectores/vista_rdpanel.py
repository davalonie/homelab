"""Adapta la vista nativa a un origen textfile, sin modificar la plantilla de scraping."""
import argparse
from copy import deepcopy
import json
import re
from pathlib import Path


def transicion(expr, corte):
    """Evalúa cada punto histórico con una sola fuente, también en ventanas de errores."""
    nuevo = re.sub(r'(?:homelab_)?rdpanel_', 'homelab_docker_rdpanel_', expr)
    nuevo = nuevo.replace('{job="node",host="proxmox"}', '{job="docker-local"}')
    return (
        f'max((({expr}) and on() (vector(time()) < {corte})) or '
        f'(({nuevo}) and on() (vector(time()) >= {corte})))'
    )


def build(corte=None):
    source=Path(__file__).resolve().parents[1]/'opcionales/rustdesk.json'
    view=json.loads(source.read_text())
    sel='{job="node",host="proxmox"}'
    valid='homelab_rdpanel_success'+sel+' and (time()-homelab_rdpanel_timestamp_seconds'+sel+' < 150) and (up'+sel+' == 1)'
    for panel in view['panels']:
        for target in panel.get('targets',[]):
            expr=target['expr'].replace('{job="rustdesk-panel"}',sel)
            target['expr']='('+expr+') and on(job,instance) (('+valid+') == 1)'
    source=deepcopy(view['panels'][0])
    source.update(id=11,title='Lectura local',description='Las lecturas de 150 s o más se ocultan. Si falla el lector se indica Error. Un fallo de lectura no implica caída del servicio.')
    source['targets'][0].update(expr=valid,legendFormat='Lectura')
    options=source['fieldConfig']['defaults']['mappings'][0]['options']
    options['0']['text']='Error'
    options['1']['text']='Correcta'
    view['panels'].insert(0,source)
    for i,panel in enumerate(view['panels'][:4]):
        panel['gridPos'].update(x=6*i,w=6)
    if corte is not None:
        if type(corte) is not int or corte <= 0:
            raise ValueError('Se requiere el instante de transición en segundos Unix')
        for panel in view['panels']:
            for target in panel.get('targets', []):
                target['expr'] = transicion(target['expr'], corte)
    return view


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corte', type=int, help='Cambio al canal privado en segundos Unix')
    print(json.dumps(build(parser.parse_args().corte),indent=2,ensure_ascii=False))

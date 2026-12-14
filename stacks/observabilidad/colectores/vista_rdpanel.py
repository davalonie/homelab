"""Adapta la vista nativa a un origen textfile, sin modificar la plantilla de scraping."""
from copy import deepcopy
import json
from pathlib import Path


def build():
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
    return view


if __name__=='__main__':
    print(json.dumps(build(),indent=2,ensure_ascii=False))

"""Escenario de cinco años sin detalle en la TSDB, para Grafana local."""
from datetime import date, timedelta
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from historico.vista import build, totals, capacity
from historico.capacidad import storage


def fixture():
    rows = []
    end = date(2026,12,12)
    for i in range(1827):
        missing = i % 99 == 4
        rows.append(dict(fecha=(end-timedelta(i)).isoformat(),
                         cpu_kwh=None if missing else .242+.015*(i%7),
                         dram_kwh=None if missing else .061,
                         cobertura=72.1 if missing else 99.3 if i==3 else 100,
                         calidad='insuficiente' if missing else 'con huecos' if i==3 else 'completo',
                         tarifa=None if i==1 else .185 if i<200 else .20))
    state = dict(timestamp=1797184800,oldest=1795975200,daily=32*2**20,window=7,
                 free=12*2**30,head=65*2**20,prometheus=512*2**20,kuma=18*2**20,
                 loki=None,policy=['90d','4GiB'])
    return rows,state


def check():
    rows,snapshot = fixture()
    assert totals(rows)['2026-12'][1::2] == ['11/31','—']
    assert totals(rows[4:5])['2026-12'][2:] == ['—','—']
    assert totals(rows)['2024'][1].endswith('/366')
    assert 'Dentro del presupuesto' in capacity(snapshot)
    assert 'Riesgo' in capacity(dict(snapshot,daily=50*2**20))
    assert 'Riesgo' in capacity(dict(snapshot,free=2**20))
    assert 'Revisar' in capacity(dict(snapshot,policy=['15d','4GiB']))
    assert 'Sin datos' in capacity(snapshot)
    with tempfile.TemporaryDirectory() as name:
        d=Path(name)
        for i in range(2):
            block=d/'prometheus'/str(i).zfill(26)
            block.mkdir(parents=True)
            (block/'meta.json').write_text(json.dumps(dict(minTime=i*86400000,maxTime=(i+1)*86400000)))
        data=storage(d)
        assert data['window']==2 and data['oldest']==0 and data['loki'] is None
    d=build(rows,snapshot)
    assert len(d['panels'])==11 and len(json.dumps(d).encode())<500000
    return d


if __name__=='__main__':
    print(json.dumps(check(), ensure_ascii=False))

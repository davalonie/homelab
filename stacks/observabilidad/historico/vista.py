#!/usr/bin/env python3
"""Genera un dashboard privado de cierres UTC sin complementos ni acceso de Grafana a SQLite."""
import argparse
import calendar
from collections import defaultdict
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time

GIB = 1024**3


def number(value, digits=3):
    return '—' if value is None else f'{value:.{digits}f}'.replace('.', ',')


def table(headers, rows):
    return '\n'.join([' | '.join(headers), ' | '.join([':---']+['---:']*(len(headers)-1))]
                     + [' | '.join(row) for row in rows])


def totals(rows):
    groups = defaultdict(list)
    for row in rows:
        day = row['fecha']
        date.fromisoformat(day)
        for period in (day[:4], day[:7]):
            groups[period].append(row)
    result = {}
    for period, group in groups.items():
        valid = [r for r in group if r['cpu_kwh'] is not None]
        energy = [r['cpu_kwh']+r['dram_kwh'] for r in valid]
        prices = [r['tarifa'] for r in valid]
        days = (365 + calendar.isleap(int(period)) if len(period)==4 else
                calendar.monthrange(*map(int, period.split('-')))[1])
        cost = sum(e*p for e,p in zip(energy, prices)) if valid and None not in prices else None
        result[period] = [period, f'{len(valid)}/{days}', number(sum(energy) if valid else None),
                          number(cost, 2)]
    return result


def detail(rows):
    matrix = []
    for r in rows:
        e = r['cpu_kwh']
        rate = r['tarifa']
        cost = None if e is None or rate is None else (e+r['dram_kwh'])*rate
        matrix.append([r['fecha'][5:], number(e), number(r['dram_kwh']), number(r['cobertura'],1),
                       number(rate,4), number(cost,4), r['calidad']])
    return table(['Mes-día','CPU','DRAM','%','€/kWh','€','Calidad'], matrix)


def capacity(data):
    if not data:
        return 'Sin lectura reciente de capacidad.'
    stamp = datetime.fromtimestamp(data['timestamp'], timezone.utc).strftime('%d/%m/%Y · %H:%M UTC')
    oldest = datetime.fromtimestamp(data['oldest'], timezone.utc).strftime('%d/%m/%Y')
    def space(item):
        return number(data[item]/GIB,3)+' GiB' if data[item] is not None else 'Sin datos'
    policy = data['policy']
    daily = data['daily']
    assessment = 'Revisar la política o esperar más bloques.'
    if daily is not None and policy[0] in ('90d','2160h','2160h0m0s') and policy[1] in ('4GB','4GiB','4294967296B'):
        projected = daily*99 + max(data['head'], 0.35*GIB)
        verdict = 'Riesgo de recorte' if projected >= min(4*GIB, data['free'] + data['prometheus']) else 'Dentro del presupuesto'
        assessment = (f'**{verdict}** · {number(projected/GIB,2)} GiB previstos para 90 días con reserva. '
                      f'Ritmo de {number(daily/2**20,1)} MiB/día en {number(data["window"],1)} días de bloques.')
    return (f'{stamp} · **{space("free")} libres** en el volumen de Prometheus. Primer bloque desde {oldest}.\n\n'
            + table(['Uso','Prometheus','Kuma','Loki'],[['Disco', space('prometheus'), space('kuma'), space('loki')]])
            + '\n\n'+assessment)


def build(rows, snapshot=None):
    if not rows:
        raise ValueError('Aún no hay cierres')
    periods = totals(rows)
    years = sorted((p for p in periods if len(p)==4), reverse=True)
    months = sorted((p for p in periods if len(p)==7), reverse=True)
    panels = []
    uid = 'homelab-historico'
    def panel(i,title,x,y,w,h,body):
        return dict(id=i, title=title, type='text', gridPos=dict(x=x,y=y,w=w,h=h),
                    options=dict(mode='markdown',content=body),transparent=False)
    def summary(keys):
        return table(['Periodo','Días','kWh','€'],[periods[p] for p in keys])
    last=rows[0]['fecha']
    recent = []
    for r in rows[:7]:
        energy = None if r['cpu_kwh'] is None else r['cpu_kwh']+r['dram_kwh']
        cost = None if energy is None or r['tarifa'] is None else energy*r['tarifa']
        recent.append([r['fecha'], number(r['cobertura'],1), number(energy), number(cost,4)])
    panels.append(panel(2,'Días UTC · CPU + DRAM',0,0,8,9,
                        table(['Fecha','%','kWh','€'], recent)))
    panels.append(panel(3,'Meses · días válidos',8,0,8,9,summary(months[:7])))
    panels.append(panel(5,'Años · días válidos',16,0,8,9,summary(years[:6])))
    valid = sum(r['cpu_kwh'] is not None for r in rows)
    partial = sum(r['calidad']=='con huecos' for r in rows)
    prices = sum(r['tarifa'] is not None and r['cpu_kwh'] is not None for r in rows)
    panels.append(panel(1,'Calidad del archivo · RAPL',0,9,12,8,
        f'**{rows[-1]["fecha"]} a {last} UTC** · Cierres fijos, independientes del selector temporal.\n\n'
        f'{valid} de {len(rows)} días válidos · {partial} con huecos · {prices} con tarifa.\n\n'
        'El % indica lecturas recibidas. Solo se suman días con al menos un 95 %. '
        'La fracción compara días válidos y naturales. El guion indica datos insuficientes o tarifa desconocida.'))
    panels.append(panel(4,'Espacio y retención',12,9,12,8,capacity(snapshot)))
    for i,year in enumerate(years):
        year_months = [m for m in months if m.startswith(year)]
        y = 17+i
        base = 100+i*20
        inner = [panel(base+1,'Meses de '+year,0,y+1,24,14,summary(year_months))]
        for j,month in enumerate(year_months):
            group = [r for r in rows if r['fecha'].startswith(month)]
            inner.append(panel(base+2+j,month+' · kWh y coste',j%2*12,y+15+(j//2)*29,12,29,detail(group)))
        panels.append(dict(id=base,title=year+' · detalle mensual y diario',type='row',
                           collapsed=True,gridPos=dict(x=0,y=y,w=24,h=1),panels=inner))
    return dict(uid=uid,title='05b · Archivo energético',schemaVersion=39,timezone='utc',
                timepicker=dict(hidden=True),time={'from':'now-7d','to':'now'},refresh='',
                tags=['homelab'],panels=panels,links=[
                    dict(type='link',title=title,url='/d/homelab-'+name+'/vista',keepTime=True,
                         includeVars=False,targetBlank=False,icon='dashboard')
                    for name,title in [('resumen','Resumen'),('energia','Energía en detalle')]])


def generate(path, target, capacity_file=None):
    with sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute('SELECT * FROM dias ORDER BY fecha DESC').fetchall()
    snapshot = None
    if capacity_file and capacity_file.exists():
        data = json.loads(capacity_file.read_text())
        if 0 <= time.time()-data['timestamp'] < 36*3600:
            snapshot = data
    text = json.dumps(build(rows,snapshot),ensure_ascii=False,allow_nan=False)
    with tempfile.NamedTemporaryFile(mode='w', dir=target.parent,delete=False) as f:
        try:
            f.write(text)
            f.flush()
            os.replace(f.name,target)
        finally:
            Path(f.name).unlink(missing_ok=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db',type=Path,required=True)
    parser.add_argument('--salida',type=Path,required=True)
    parser.add_argument('--capacidad',type=Path)
    opt = parser.parse_args()
    generate(opt.db,opt.salida,opt.capacidad)

#!/usr/bin/env python3
"""Cierra días UTC de Intel RAPL en SQLite. Cada operación es explícita."""
import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import os
import sqlite3
import time
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path

if __package__:
    from .exportar import query, selector
else:
    from exportar import query, selector

DAY = 86400
STEP = 15
EXPECTED = DAY // STEP
DOMAINS = ('package', 'dram')
SCHEMA = """
CREATE TABLE IF NOT EXISTS dias (
    fecha TEXT PRIMARY KEY NOT NULL,
    cpu_kwh REAL, dram_kwh REAL,
    cobertura REAL NOT NULL, calidad TEXT NOT NULL,
    muestras_cpu INTEGER NOT NULL, muestras_dram INTEGER NOT NULL,
    saltos_cpu INTEGER NOT NULL, saltos_dram INTEGER NOT NULL,
    hueco_s REAL NOT NULL, origen TEXT NOT NULL,
    tarifa REAL CHECK(tarifa >= 0),
    CHECK((cpu_kwh IS NULL) = (dram_kwh IS NULL)),
    CHECK((cpu_kwh IS NULL) = (calidad IN ('sin datos', 'insuficiente')))
)
"""


def iso(start):
    return datetime.fromtimestamp(start, timezone.utc).date().isoformat()


def midnight(day):
    return (date.fromisoformat(day) - date(1970, 1, 1)).days * DAY


def count_and_energy(values, start):
    """Equivalente escalar de extrapolatedRate para contadores float sin timestamp de inicio."""
    n = len(values)
    delta = values[-1][1] - values[0][1] if n else 0
    prev_time, prev_value = start * 1000, 0
    gap, resets = 0, 0
    for stamp, value in values:
        gap = max(gap, stamp - prev_time)
        if value < prev_value:
            resets += 1
            delta += prev_value
        prev_time, prev_value = stamp, value
    end = (start + DAY) * 1000
    gap = max(gap, end - prev_time) / 1000
    if n < 2:
        return n, resets, gap, None

    length = (values[-1][0] - values[0][0]) / 1000
    mean = length / (n - 1)

    def edge(ms):
        seconds = ms / 1000
        return mean / 2 if seconds >= 1.1 * mean else seconds

    left = edge(values[0][0] - start * 1000)
    if delta > 0:
        left = min(left, length * (values[0][1] / delta))
    right = edge(end - prev_time)
    kwh = delta * ((length + left + right) / length) / 3_600_000
    if not math.isfinite(kwh) or kwh < 0:
        raise ValueError('Incremento no válido')
    return n, resets, gap, kwh


def group(raw, end):
    """La muestra exacta de medianoche pertenece al día que termina, igual que [1d]."""
    grouped = {}
    prev = 0
    for stamp, value in raw:
        ms = round(stamp * 1000)
        joules = float(value)
        if not (prev < ms <= end * 1000 and math.isfinite(joules) and joules >= 0):
            raise ValueError('Muestra inválida, duplicada o fuera de orden')
        prev = ms
        day = ((ms - 1) // (DAY * 1000)) * DAY
        if day + DAY <= end:
            grouped.setdefault(day, []).append((ms, joules))
    return grouped


def save_days(db, grouped, start, stop, source, check=None):
    """Conservar el mejor corte. Nunca combinar valores de dos cortes distintos."""
    for day in range(start, stop, DAY):
        cpu, dram = [count_and_energy(grouped[key].get(day, []), day) for key in DOMAINS]
        n, m = cpu[0], dram[0]
        if check is not None:
            for domain, result in zip(DOMAINS, (cpu, dram)):
                expected = check[domain].get(day + DAY)
                actual = result[-1]
                if (expected is None) != (actual is None) or (
                        actual is not None and not math.isclose(actual, expected, abs_tol=1e-10, rel_tol=1e-10)):
                    raise ValueError(f'{iso(day)} {domain} difiere de increase. Se cancela el cierre')
        if max(n, m) > EXPECTED * 1.05:
            raise ValueError('Cadencia incompatible con el intervalo de 15 segundos')
        if not n + m and not db.execute('SELECT 1 FROM dias LIMIT 1').fetchone():
            continue  # No atribuir un periodo anterior al primer dato conocido.
        coverage = 100 * min(n, m) / EXPECTED
        gap = max(cpu[2], dram[2])
        energy = (None, None)
        if coverage < 95:
            quality = 'insuficiente' if n + m else 'sin datos'
        else:
            quality = 'con huecos' if coverage < 100 or gap > STEP * 1.5 else 'completo'
            energy = (cpu[3], dram[3])
        db.execute("""
            INSERT INTO dias (fecha, cpu_kwh, dram_kwh, cobertura, calidad, muestras_cpu,
                              muestras_dram, saltos_cpu, saltos_dram, hueco_s, origen)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(fecha) DO UPDATE SET
                cpu_kwh=excluded.cpu_kwh, dram_kwh=excluded.dram_kwh, cobertura=excluded.cobertura,
                calidad=excluded.calidad, muestras_cpu=excluded.muestras_cpu,
                muestras_dram=excluded.muestras_dram, saltos_cpu=excluded.saltos_cpu,
                saltos_dram=excluded.saltos_dram, hueco_s=excluded.hueco_s, origen=excluded.origen
            WHERE excluded.muestras_cpu >= dias.muestras_cpu AND excluded.muestras_dram >= dias.muestras_dram
              AND (excluded.muestras_cpu + excluded.muestras_dram > dias.muestras_cpu + dias.muestras_dram
                   OR excluded.hueco_s < dias.hueco_s)
        """, (iso(day), *energy, min(100, coverage), quality, n, m, cpu[1], dram[1], gap, source))


def checked_bytes(path):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    lines = (path.parent / 'SHA256SUMS').read_text().splitlines()
    if [line for line in lines if line.endswith('  ' + path.name)] != [f'{digest}  {path.name}']:
        raise ValueError('SHA-256 incorrecto o ausente')
    return raw, digest


def import_archive(db, path):
    raw, digest = checked_bytes(path)
    data = json.loads(gzip.decompress(raw))
    end = int(data['end'])
    grouped = {dom: group(data[dom], end) for dom in DOMAINS}
    first = min(d for days in grouped.values() for d in days)
    save_days(db, grouped, first, end // DAY * DAY, 'RAPL · SHA-256 ' + digest)


def live(db, now):
    """Dos series y dos referencias PromQL por lote semanal. Releer al menos dos días."""
    stop = (now - 60) // DAY * DAY
    last = db.execute('SELECT max(fecha) FROM dias').fetchone()[0]
    start = min(stop - 2*DAY, midnight(last)) if last else stop - 90*DAY
    if start < stop - 90*DAY:
        # Una interrupción superior a la retención deja fechas sin datos.
        save_days(db, {k: {} for k in DOMAINS}, start + DAY, stop - 90*DAY, 'Fuera de retención')
        start = stop - 90*DAY
    for begin in range(start, stop, 7*DAY):
        end = min(begin + 7*DAY, stop)
        days = (end - begin) // DAY
        grouped, check = {}, {}
        for domain in DOMAINS:
            name = selector(domain)
            raw = query(f'{name}[{days}d]', end)
            refs = query(f'(increase({name}[1d])/3600000)[{days}d:1d]', end)
            if len(raw) > 1 or len(refs) > 1:
                raise ValueError('Se requiere una sola serie por dominio')
            grouped[domain] = group(raw[0]['values'] if raw else [], end)
            check[domain] = {t: float(v) for t, v in refs[0]['values']} if refs else {}
        save_days(db, grouped, begin, end, 'RAPL · Prometheus · increase[1d]', check)
    if not db.execute('SELECT 1 FROM dias LIMIT 1').fetchone():
        raise ValueError('No hay días cerrados con muestras')


def prices(db, path):
    dates = set()
    raw = path.read_bytes()
    source = hashlib.sha256(raw).hexdigest()
    db.execute("""CREATE TABLE IF NOT EXISTS origen_tarifa (
                    fecha TEXT PRIMARY KEY NOT NULL REFERENCES dias(fecha), sha256 TEXT NOT NULL)""")
    with io.StringIO(raw.decode('utf-8'), newline='') as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ['fecha', 'eur_kwh']:
            raise ValueError('Se espera fecha,eur_kwh')
        for row in reader:
            day = row['fecha']
            if None in row or row['eur_kwh'] is None or day in dates or day != iso(midnight(day)):
                raise ValueError('Fecha repetida o formato de tarifa inválido')
            dates.add(day)
            value = None if row['eur_kwh'] == '' else float(row['eur_kwh'])
            if value is not None and not (math.isfinite(value) and value >= 0):
                raise ValueError('La tarifa debe ser finita y no negativa')
            if db.execute('UPDATE dias SET tarifa=? WHERE fecha=?', (value, day)).rowcount != 1:
                raise ValueError('Fecha sin cierre en el archivo')
            db.execute('INSERT OR REPLACE INTO origen_tarifa (fecha, sha256) VALUES (?, ?)', (day, source))


def inspect(db):
    if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise ValueError('SQLite no supera la comprobación de integridad')
    return db.execute('SELECT min(fecha), max(fecha), count(*), count(cpu_kwh), count(tarifa) FROM dias').fetchone()


def backup(db, directory):
    directory.mkdir(mode=0o700, exist_ok=False)
    path = directory / 'diario.sqlite'
    with closing(sqlite3.connect(path)) as copy:
        db.backup(copy)
        inspect(copy)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    (directory / 'SHA256SUMS').write_text(f'{digest}  {path.name}\n')


def restore(directory, dest):
    raw, _ = checked_bytes(directory / 'diario.sqlite')
    with closing(sqlite3.connect(':memory:')) as check:
        check.deserialize(raw)
        inspect(check)
    with dest.open('xb') as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', type=Path, required=True)
    ops = parser.add_mutually_exclusive_group(required=True)
    ops.add_argument('--importar', type=Path, help='rapl.json.gz con SHA256SUMS')
    ops.add_argument('--cerrar', action='store_true', help='Consultar Prometheus local')
    ops.add_argument('--tarifas', type=Path, help='CSV privado, una fila por día UTC')
    ops.add_argument('--exportar', type=Path, help='Directorio privado nuevo')
    ops.add_argument('--restaurar', type=Path, help='Directorio exportado. La base destino debe ser nueva')
    ops.add_argument('--estado', action='store_true')
    args = parser.parse_args()
    if args.restaurar:
        restore(args.restaurar, args.db)
    mode = 'rwc' if args.importar or args.cerrar else ('rw' if args.tarifas else 'ro')
    with closing(sqlite3.connect(args.db.resolve().as_uri()+'?mode='+mode, uri=True)) as db:
        with db:
            if mode == 'rwc':
                db.execute(SCHEMA)
                db.execute('BEGIN IMMEDIATE')
                if args.importar:
                    import_archive(db, args.importar)
                else:
                    live(db, int(time.time()))
            elif args.tarifas:
                prices(db, args.tarifas)
            elif args.exportar:
                backup(db, args.exportar)
            print('Inicio, fin, días, válidos y con tarifa', *inspect(db))


if __name__ == '__main__':
    main()

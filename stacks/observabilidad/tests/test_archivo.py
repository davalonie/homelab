"""Prueba de cierres UTC. ARCHIVO_PROMQL=1 añade Prometheus aislado en Docker local."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

STACK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(STACK))
from historico import archivo as a, publicar, vista

EPOCH = a.midnight('2024-02-28')


def rows(db):
    return db.execute('SELECT * FROM dias ORDER BY fecha').fetchall()


def samples():
    # 28 de febrero a 2 de marzo completos en el calendario. Solo el 3 queda abierto.
    data = {'end': EPOCH + 4 * a.DAY + 30}
    for domain, watts in zip(a.DOMAINS, [8, 2]):
        series = []
        for i in range(1, 4 * a.EXPECTED + 3):
            day, index = divmod(i - 1, a.EXPECTED)
            if day == 3 or (day == 1 and index in range(201, 489)):
                continue
            if domain == 'dram' and day == 2 and index in range(201, 490):
                continue
            seconds = i * a.STEP
            value = (seconds - (4500 if seconds > 4500 else 0)) * watts
            series.append([EPOCH + seconds, str(value)])
        data[domain] = series
    return data


def write_archive(directory):
    raw = gzip.compress(json.dumps(samples()).encode())
    path = directory / 'rapl.json.gz'
    path.write_bytes(raw)
    (directory / 'SHA256SUMS').write_text(hashlib.sha256(raw).hexdigest() + '  rapl.json.gz\n')
    return path


class Archivo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = write_archive(self.root)
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.execute(a.SCHEMA)
        with self.db:
            a.import_archive(self.db, self.src)

    def test_calendar(self):
        dates = self.db.execute('SELECT fecha, calidad FROM dias ORDER BY fecha').fetchall()
        self.assertEqual(dates, [('2024-02-28', 'completo'), ('2024-02-29', 'con huecos'),
                                 ('2024-03-01', 'insuficiente'), ('2024-03-02', 'sin datos')])
        self.assertEqual(a.group([[EPOCH + a.DAY, '1']], EPOCH + a.DAY),
                         {EPOCH: [((EPOCH + a.DAY)*1000, 1)]})

    def test_threshold_and_resets(self):
        good, edge, short, absent = rows(self.db)
        self.assertAlmostEqual(good[1], 0.192)
        self.assertAlmostEqual(good[2], 0.048)
        self.assertEqual(good[7:9], (1, 1))
        self.assertEqual(edge[3], 95)
        self.assertAlmostEqual(edge[1] + edge[2], 0.24)
        self.assertLess(short[3], 95)
        self.assertEqual(short[1:3], (None, None))
        self.assertEqual(absent[1:3], (None, None))
        self.assertEqual(absent[9], a.DAY)

    def test_no_downgrade(self):
        first = rows(self.db)
        a.import_archive(self.db, self.src)
        raw = samples()
        grouped = {d: a.group(raw[d][50:], raw['end']) for d in a.DOMAINS}
        a.save_days(self.db, grouped, EPOCH, EPOCH + a.DAY, 'Corte posterior incompleto')
        self.assertEqual(rows(self.db), first)

    def test_tariffs(self):
        csv = self.root / 'prices.csv'
        csv.write_text('fecha,eur_kwh\n2024-02-28,0.2\n2024-02-29,0.31\n2024-03-01,0\n')
        with self.db:
            a.prices(self.db, csv)
            a.import_archive(self.db, self.src)
        self.assertEqual([r[-1] for r in rows(self.db)], [0.2, 0.31, 0, None])
        self.assertEqual(self.db.execute('SELECT DISTINCT sha256 FROM origen_tarifa').fetchall(),
                         [(hashlib.sha256(csv.read_bytes()).hexdigest(),)])
        total, = self.db.execute('SELECT sum((cpu_kwh + dram_kwh) * tarifa) FROM dias').fetchone()
        self.assertAlmostEqual(total, 0.24 * (0.2 + 0.31))
        for bad in ['nan', '-1', 'inf', '0,31', '0.21\n2024-02-28,0.20']:
            csv.write_text('fecha,eur_kwh\n2024-02-28,'+bad+'\n')
            with self.assertRaises(ValueError), self.db:
                a.prices(self.db, csv)
            self.assertEqual(rows(self.db)[0][-1], 0.2)
        csv.write_text('fecha,eur_kwh\n2024-02-28,\n')
        a.prices(self.db, csv)
        self.assertIsNone(rows(self.db)[0][-1])

    def test_restore_after_expiry(self):
        dest, copy = self.root / 'restored.sqlite', self.root / 'copy'
        original = rows(self.db)
        self.src.unlink()
        with patch.object(a, 'query', return_value=[]), self.db:
            a.live(self.db, EPOCH + 5*366*a.DAY + 600)
        self.assertEqual(rows(self.db)[:4], original)
        self.assertEqual(len(rows(self.db)), 5*366)
        a.backup(self.db, copy)
        a.restore(copy, dest)
        restored = sqlite3.connect(f'{dest.as_uri()}?mode=ro', uri=True)
        self.addCleanup(restored.close)
        self.assertEqual(rows(restored), rows(self.db))
        source = self.root / 'dashboard'
        target = self.root / 'historico.json'
        vista.generate(dest, source)
        publicar.publish(source, target)
        dashboard = json.loads(target.read_bytes())
        self.assertEqual(dashboard['uid'], 'homelab-historico')
        self.assertIn('0,192', target.read_text())
        self.assertIn('0,048', target.read_text())
        with self.assertRaises(FileExistsError):
            a.restore(copy, dest)
        (copy / 'diario.sqlite').write_bytes(b'prueba')
        with self.assertRaises(ValueError):
            a.restore(copy, self.root / 'broken.sqlite')

    def test_safe_publish(self):
        target = self.root / 'historico.json'
        target.write_text('{"uid": "otra-vista"}')
        source = self.root / 'new'
        source.write_text('{"uid": "homelab-historico", "panels": []}')
        with self.assertRaises(ValueError):
            publicar.publish(source, target)
        self.assertEqual(json.loads(target.read_text())['uid'], 'otra-vista')
        target.unlink()
        source.unlink()
        source.symlink_to(self.src)
        with self.assertRaises(ValueError):
            publicar.publish(source, target)
        self.assertFalse(target.exists())

    def test_validation(self):
        self.src.write_bytes(b'prueba')
        with self.assertRaises(ValueError):
            a.import_archive(self.db, self.src)
        for series in ([[1, '1'], [1, '2']], [[30, '1'], [15, '2']], [[1, 'nan']], [[1, '-1']]):
            with self.assertRaises(ValueError):
                a.group(series, EPOCH)
        with self.assertRaises(ValueError), patch.object(a, 'query', return_value=[{}, {}]):
            a.live(self.db, EPOCH + 4*a.DAY + 300)
        with self.assertRaises(ValueError), patch.object(a, 'query', return_value=[
                {'values': [[EPOCH + 3*a.DAY, '1'], [EPOCH + 4*a.DAY, '3']]}]):
            a.live(self.db, EPOCH + 4*a.DAY + 300)

    @unittest.skipUnless(os.environ.get('ARCHIVO_PROMQL') == '1', 'Prometheus local opcional')
    def test_prometheus(self):
        # Usar el mismo Prometheus de las pruebas de energía y repetir las consultas del cierre.
        sys.path.insert(0, str(STACK / 'tests'))
        from energia import LAB
        path = Path(os.environ.get('RAPL_EXPORT', self.src))
        raw, _ = a.checked_bytes(path)
        data = json.loads(gzip.decompress(raw))
        now = data['end'] // a.DAY * a.DAY + 600
        image, = [l.split()[1] for l in (STACK/'compose.yaml').read_text().splitlines()
                  if l.strip().startswith('image: prom/prometheus:')]
        lines = []
        for key in a.DOMAINS:
            labels = '{job="node",host="proxmox",path="/intel-rapl:0'+(':2' if key == 'dram' else '')+'"}'
            family = 'node_rapl_'+key+'_joules_total'
            lines.extend((stamp, f'{family}{labels} {float(value)!r} {stamp:.3f}\n') for stamp, value in data[key])
        om, cfg = self.root / 'rapl.om', self.root / 'rapl.yml'
        with om.open('w') as stream:
            stream.writelines(s for _, s in sorted(lines))
            stream.write('# EOF\n')
        cfg.write_text('storage:\n  tsdb:\n    retention:\n      time: 120d\n')
        om.chmod(0o644)
        cfg.chmod(0o644)
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute(a.SCHEMA)
        with patch.object(a, 'query', return_value=[]) as mock, self.assertRaisesRegex(ValueError, 'No hay días'):
            a.live(db, now)
        calls = [call.args for call in mock.call_args_list]
        requests = [dict(query=expr, time=t) for expr, t in calls]
        panel = next(p for p in json.loads((STACK/'grafana/dashboards/energia.json').read_text())['panels']
                     if p['id'] == 6)
        requests += [dict(query=t['expr'], start=now-600-90*a.DAY, end=now-600, step=a.DAY)
                     for t in panel['targets']]
        batch = ''.join(('query_range ' if 'step' in r else 'query ') + urlencode(r) + '\n' for r in requests)
        command = ['docker', 'run', '--pull=never', '--rm', '--network=none', '-i', '--volume', '/prometheus',
                   '-v', f'{om}:/tmp/rapl.om:ro', '-v', f'{cfg}:/tmp/rapl.yml:ro',
                   '--entrypoint', '/bin/sh', image, '-ec', LAB]
        result = subprocess.run(command, input=batch, text=True, stdout=subprocess.PIPE, check=True)
        answers = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual(len(answers), len(requests))
        self.assertTrue(all(ans['status'] == 'success' and not ans.get('warnings') for ans in answers))
        results = [ans['data']['result'] for ans in answers]
        replay = dict(zip(calls, results[:len(calls)], strict=True))
        with patch.object(a, 'query', side_effect=lambda *args: replay[args]), db:
            a.live(db, now)
        self.db.execute('DELETE FROM dias')
        a.import_archive(self.db, path)
        self.assertEqual([r[:10] for r in rows(db)], [r[:10] for r in rows(self.db)])
        for i, series in enumerate(results[len(calls):], 1):
            values = dict(series[0]['values']) if series else {}
            for row in rows(db):
                end = a.midnight(row[0]) + a.DAY
                if row[i] is None:
                    self.assertNotIn(end, values)
                else:
                    self.assertAlmostEqual(row[i], float(values[end]), delta=1e-10)
        print('Días contrastados con cierre y panel diario', a.inspect(db)[2])


if __name__ == '__main__':
    unittest.main()

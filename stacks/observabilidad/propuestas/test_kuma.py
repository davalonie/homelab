import json
from pathlib import Path
import sqlite3
import unittest
from fuente_kuma import compose, contrastar, monitores, trabajo


class Kuma(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.execute('create table monitor(id text,url text,hostname text,port integer,active integer,type text)')
        self.db.execute("insert into monitor values('2','https://example.org/a',null,null,1,'http')")
        self.row = dict(monitor_url="https://example.org/a", monitor_id="2", monitor_type="http",
                        monitor_hostname="", monitor_port="", estado=1)
        self.names = {'2':'Web'}

    def test_change(self):
        old = dict(self.row, monitor_url="https://example.org/b", estado=0)
        current = monitores(self.db, [old, self.row], self.names)
        config = trabajo(current, self.names)
        self.assertNotIn('example.org', config)
        job, = json.loads(config)['scrape_configs']
        self.assertEqual(job['metric_relabel_configs'][-1]['regex'], '__name__|job|instance|servicio')
        with self.assertRaises(ValueError):
            monitores(self.db, [self.row, self.row], self.names)
        self.db.execute('update monitor set active=0')
        with self.assertRaises(ValueError):
            monitores(self.db, [self.row], self.names)

    def test_source(self):
        expected = {'2':self.row}
        labels = dict(__name__='monitor_status', job='kuma', instance='kuma:3001', servicio='Web')
        row = dict(metric=labels, value=[1,'1'])
        self.assertEqual(contrastar(expected,self.names,[row]), {'monitor_status':1})
        for result in ([], [row,row], [dict(row,value=[1,'0'])], [dict(row,metric=dict(labels,monitor_id='2'))]):
            with self.assertRaises(ValueError):
                contrastar(expected,self.names,result)

    def test_compose(self):
        text = (Path(__file__).resolve().parents[1]/'compose.yaml').read_text()
        updated = compose(text)
        self.assertEqual([x for x in updated.splitlines() if 'retention' in x or '90d' in x],
                         [x for x in text.splitlines() if 'retention' in x or '90d' in x])
        with self.assertRaises(ValueError):
            compose(updated)

class Instalacion(unittest.TestCase):
    def test_revision(self):
        # El CLI real de Compose solo interpola el ejemplo. No arranca servicios.
        import contextlib
        import shutil
        import tempfile
        from unittest.mock import patch
        import instalar_kuma as inst
        base = Path(__file__).resolve().parents[1]
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('create table monitor(id text,url text,hostname text,port integer,active integer,type text)')
        db.execute("insert into monitor values('2','https://example.org/a',null,null,1,'http')")
        row = dict(monitor_url="https://example.org/a", monitor_id="2", monitor_type="http",
                   monitor_hostname="", monitor_port="", estado=1)
        original = inst.docker
        def docker(*args,stdin=None):
            if args[0]=='exec':
                self.assertIn('scrape_config', stdin)
                return ''
            return original(*args,stdin=stdin)
        with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
            shutil.copyfile(base/'compose.yaml','compose.yaml')
            shutil.copyfile(base/'.env.example','.env')
            Path('secrets').mkdir(mode=0o700)
            with (patch.object(inst,'leer',return_value=(db,[row])),
                  patch.object(inst,'volume',return_value='/data'),
                  patch.object(inst,'validate',return_value=True),
                  patch.object(inst,'docker',side_effect=docker)):
                inst.run({'2':'Demo'})
                self.assertFalse(inst.SECRET.exists())
                self.assertEqual(inst.CONFIG.read_bytes(),(base/'compose.yaml').read_bytes())

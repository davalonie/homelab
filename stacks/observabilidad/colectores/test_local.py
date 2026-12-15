"""Comprueba la generación aislada de la configuración para Prometheus."""
import unittest
from pathlib import Path

from preparar_local import DESTINO, preparar


class Canal(unittest.TestCase):
    def setUp(self):
        self.base = (Path(__file__).resolve().parents[1] / 'compose.yaml').read_text()

    def test_sin_duplicar(self):
        generado = preparar(self.base)
        self.assertEqual(generado.count('job_name: docker-local'), 1)
        self.assertIn('target: ' + DESTINO, generado)
        self.assertIn('create_host_path: false', generado)
        self.assertIn('__unix_socket__: ' + DESTINO + '/metrics.sock', generado)
        self.assertNotIn('docker.sock', generado)
        for entrada in (generado, '', self.base * 2, self.base.replace('scrape_configs:', 'otro:')):
            with self.assertRaises(ValueError):
                preparar(entrada)

    def test_archivos_externos(self):
        externo = '      scrape_config_files: [/run/secrets/kuma_scrape]\n'
        generado = preparar(self.base.replace('      scrape_configs:', externo + '      scrape_configs:'))
        self.assertEqual(generado.count(externo), 1)
        self.assertEqual(generado.count('job_name: docker-local'), 1)

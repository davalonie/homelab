"""Entradas sintéticas. La comprobación de motores se ejecuta en tests/servicios.sh."""
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from urllib.parse import parse_qs, urlsplit

from enlace_logs import enlace
from servicios import convertir, exponer


class Servicios(unittest.TestCase):
    def test_enlace(self):
        url = enlace("caddy")["url"].replace("${__from}", "123").replace("${__to}", "456")
        panel = json.loads(parse_qs(urlsplit(url).query)["panes"][0])["logs"]
        self.assertEqual(panel["range"], {"from": "123", "to": "456"})
        self.assertEqual(panel["datasource"], "homelab-loki")
        self.assertEqual(panel["queries"][0]["expr"], '{aplicacion="caddy"}')
        with self.assertRaises(ValueError):
            enlace('abc"')

    def test_fuentes_json(self):
        for nombre, respuesta, esperado in (
            ("radarr", {"totalCount": 17, "errors": True, "warnings": False}, ("queue_has_errors", 1)),
            ("sonarr", {"totalCount": 1, "errors": False, "warnings": True}, ("queue_items", 1)),
            ("seerr", {"pending": 2, "processing": 4}, ("pending_requests", 2)),
            ("qbittorrent", {"dl_info_speed": 300, "up_info_speed": 42}, ("download_bytes_per_second", 300)),
            ("pihole", {"queries": {"total": 10, "blocked": 1, "cached": 3, "forwarded": 5}}, ("dns_blocked", 1)),
        ):
            with self.subTest(nombre):
                respuesta["extra"] = "reservado"
                valores = convertir(nombre, json.dumps(respuesta))
                self.assertIn(esperado, valores.items())
                self.assertNotIn("reservado", exponer(nombre, valores, 100))

    def test_cola_immich(self):
        datos = [{"statistics": {"active": 2, "waiting": 3, "failed": 7, "delayed": 1}},
                 {"statistics": {"active": 1, "waiting": 0, "failed": 0, "delayed": 2}}]
        self.assertEqual(convertir("immich", json.dumps(datos)),
                         {"jobs_active": 3, "jobs_waiting": 3, "jobs_failed": 7, "jobs_delayed": 3})

    def test_jellyfin(self):
        datos = [{"NowPlayingItem": {}, "PlayState": {"IsPaused": True}},
                 {"NowPlayingItem": {}, "PlayState": {"IsPaused": False, "PlayMethod": "Transcode"}},
                 {"PlayState": {"IsPaused": False}}]
        self.assertEqual(convertir("jellyfin", json.dumps(datos)), {"playing_sessions": 1, "transcoding_sessions": 1})
        del datos[1]["PlayState"]["PlayMethod"]
        self.assertNotIn("transcoding_sessions", convertir("jellyfin", json.dumps(datos)))

    def test_jellyfin_sin_actividad_o_invalido(self):
        for datos in ([], [{"NowPlayingItem": None}]):
            self.assertEqual(convertir("jellyfin", json.dumps(datos))["playing_sessions"], 0)
        with self.assertRaises(ValueError):
            convertir("jellyfin", '[{"NowPlayingItem":"inesperado"}]')

    def test_datos_duplicados(self):
        for servicio in ("redis", "valkey"):
            with self.assertRaises(ValueError):
                convertir(servicio, "connected_clients:2\nconnected_clients:3\n")

    def test_autenticaciones(self):
        datos = [{"action": "login", "count": 2}, {"action": "login", "count": 1},
                 {"action": "login_failed", "count": 4}, {"action": "logout", "count": 9}]
        self.assertEqual(convertir("authentik-eventos", json.dumps(datos)), {"login_events": 3, "login_failed_events": 4})
        with self.assertRaises(ValueError):
            convertir("authentik-eventos", "[]")

    @unittest.skipUnless(find_spec("prometheus_client"), "Requiere prometheus-client")
    def test_filtros_nativos(self):
        for servicio, nombre, salida in (
            ("authentik", "authentik_tasks_queued", "queued_tasks"),
            ("tailscale", "tailscaled_inbound_bytes_total", "inbound_bytes_total"),
        ):
            texto = nombre + '{tipo="reservado"} 2\n' + nombre + '{tipo="otro"} 4\n'
            datos = convertir(servicio, texto)
            self.assertEqual(datos, {salida: 6})
            self.assertNotIn("reservado", exponer(servicio, datos, 100))

    @unittest.skipUnless(find_spec("prometheus_client"), "Requiere prometheus-client")
    def test_exposicion_invalida(self):
        marca = 'media_scan_last{success="true"} 100\n'
        self.assertEqual(convertir("navidrome", marca), {"scan_success_timestamp_seconds": 100})
        for servicio, texto in (("navidrome", marca * 2),
                                ("caddy", "caddy_config_last_reload_successful 2\n"),
                                ("caddy", "caddy_config_last_reload_successful NaN\n"),
                                ("tailscale", "tailscaled_inbound_bytes_total 1e308\n" * 2)):
            with self.assertRaises(ValueError):
                convertir(servicio, texto)

    def test_fallo_descarta_lectura_anterior(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = [sys.executable, "-B", str(Path(__file__).with_name("servicios.py")), "seerr", "--directorio", tmp]
            subprocess.run(args, input=b'{"pending":0,"processing":1}', check=True)
            salida = Path(tmp) / "app-seerr.prom"
            self.assertIn('pending_requests{servicio="seerr"} 0', salida.read_text())
            fallo = subprocess.run(args, input=b'{"pending":"reservado"}', capture_output=True)
            self.assertNotEqual(fallo.returncode, 0)
            self.assertNotIn(b"reservado", fallo.stderr)
            self.assertNotIn("pending_requests", salida.read_text())
            self.assertIn('read_success{servicio="seerr"} 0', salida.read_text())


if __name__ == "__main__":
    unittest.main()

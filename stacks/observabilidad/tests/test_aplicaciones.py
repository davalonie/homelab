"""Contratos de los lectores y navegación entre paneles sin datos privados."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

STACK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STACK / "colectores"), str(STACK / "colectores/envio")]
import aplicaciones as a
import fuentes
import lotes
import vistas_servicios as vistas


def ceros(motor):
    return {k: dict.fromkeys(v, 0) for k, v in a.CONTRATO[motor].items()}


class Aplicaciones(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for k in ("salida", "estado", "eventos"):
            (self.base / k).mkdir()

    def test_presupuesto(self):
        total = "".join(a.render(m, ceros(m), 1) for m in a.CONTRATO)
        self.assertEqual(len(total.splitlines()), 256)
        self.assertEqual(total.count("homelab_app_success{"), 33)
        self.assertEqual(total.count("bucket{"), len(a.CORTES))
        self.assertIn("== 33)", (STACK / "propuestas/alertas.yaml").read_text())
        self.assertIn("sample_limit: 288", (STACK / "colectores/apps-local.yaml").read_text())

    def test_filtrado(self):
        for invalido in (True, float("inf"), float("nan"), -1, 2**53, "cadena"):
            d = ceros("vpn")
            d["tailscale"]["entrada"] = invalido
            with self.assertRaises(ValueError):
                a.render("vpn", d, 1)
        for nombre in ("inventado", "redis_immich"):
            d = ceros("apps")
            d[nombre] = {"clave": "sensible"}
            with self.assertRaises(ValueError):
                a.render("apps", d, 1)

    def test_parcial(self):
        d = ceros("apps")
        d["jellyfin"] = None
        lotes.publicar({"motor": "apps"}, {"v": 1, "t": 60, "datos": d}, 60, self.base)
        txt = (self.base / "salida/apps.prom").read_text()
        self.assertIn('success{servicio="jellyfin"} 0', txt)
        self.assertNotIn('servicio="jellyfin",campo=', txt)
        self.assertIn('success{servicio="immich"} 1', txt)

    def test_http_y_eventos(self):
        hosts = {k + ".invalid": k for k in a.PROXY}
        txt = b'caddy_http_request_duration_seconds_count{handler="subroute",host="grafana.invalid",code="502",method="GET"} 2\n'
        r = fuentes.proxy(
            txt + txt.replace(b"subroute", b"reverse_proxy") + txt.replace(b"grafana", b"otro"), hosts
        )
        self.assertEqual(sum(f.get("c5", 0) for f in r.values()), 2)
        for fecha, d in [(60, ceros("caddy")), (120, r), (180, r), (240, ceros("caddy"))]:
            lotes.publicar({"motor": "caddy"}, {"v": 1, "t": fecha, "datos": d}, fecha, self.base)
        logs = (self.base / "eventos/proxy.log").read_text()
        self.assertNotIn("invalid", logs)
        self.assertEqual(logs.count("incremento_c5"), 1)
        self.assertNotIn("502", logs)

    def test_vpn(self):
        info = b'{"BackendState":"Running","Peer":{"privado":{"Online":true}}}'
        metrics = b'tailscaled_inbound_bytes_total{path="direct_ipv6"} 5\ntailscaled_inbound_bytes_total{path="derp"} 2\n'
        with patch.object(fuentes, "ejecutar", side_effect=[info, metrics]):
            d = fuentes.vpn()
        self.assertEqual(d["tailscale"]["entrada"], 7)
        self.assertEqual(d["tailscale"]["entrada_directa"], 5)
        self.assertNotIn("privado", a.render("vpn", d, 1))

    def test_vistas(self):
        (self.base / "red.json").write_text('{"links":[]}')
        for _ in range(2):
            vistas.generar(self.base)
        self.assertEqual(len(json.loads((self.base / "red.json").read_text())["links"]), 2)
        self.assertEqual(len(list(self.base.glob("*.json"))), 9)
        for k in vistas.TITULOS:
            d = json.loads((self.base / (k + ".json")).read_text())
            self.assertEqual(d["uid"], "homelab-" + k)
            ids = set()
            for p in d["panels"]:
                self.assertNotIn(p["id"], ids)
                ids.add(p["id"])
                self.assertLessEqual(p["gridPos"]["x"] + p["gridPos"]["w"], 24)
                for t in p.get("targets", []):
                    self.assertNotIn("homelab_mssql", t["expr"])
        self.assertIn("vista?${__url_time_range}&var-servicio=", (self.base / "proxy.json").read_text())


if __name__ == "__main__":
    unittest.main()

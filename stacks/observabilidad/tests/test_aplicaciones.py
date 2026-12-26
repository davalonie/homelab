"""Contratos de los lectores y navegación entre paneles sin datos privados."""

import json
import re
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

STACK = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(STACK / "colectores"), str(STACK / "colectores/envio")]
import aplicaciones as a
import fuentes
import lotes
import seguridad
import cortafuegos
import vistas_servicios as vistas


def ceros(motor):
    return {k: dict.fromkeys(v, 0) for k, v in a.CONTRATO[motor].items()}


class Aplicaciones(unittest.TestCase):
    def test_motor_distingue_cli_y_registros(self):
        fecha = b"2026-01-15T10:00:00.000000001Z "
        salida = b"WARNING: Error loading config file: permission denied\n" + b"\n".join(
            fecha + msg
            for msg in (
                b"INFO new relay request probe",
                b"ERROR hbbr timeout",
                b"WARN hbbs probe failed",
                b"FATAL service",
                b"INFO relay closed",
            )
        )
        with patch.object(
            seguridad.subprocess, "check_output", side_effect=[b"abc", salida]
        ) as cmd:
            estado = {}
            seguridad.motor(estado)
        self.assertIn("--timestamps", cmd.call_args.args[0])
        self.assertEqual(
            len({call.kwargs["env"]["DOCKER_CONFIG"] for call in cmd.call_args_list}), 1
        )
        self.assertEqual(
            estado["total"],
            dict(sondas=1, hbbs_avisos=1, hbbr_avisos=1, panel_avisos=1, truncado=0),
        )

    def test_admin_ventana_y_privacidad(self):
        ahora = 1_800_000_000_000
        bd = self.base / "panel.db"
        with closing(sqlite3.connect(bd)) as db, db:
            db.execute("CREATE TABLE admin_audit(action TEXT,created_at INTEGER)")
            db.executemany(
                "INSERT INTO admin_audit VALUES (?,?)",
                [
                    ("settings.update", ahora - 86_400_000),
                    ("user.delete", ahora - 86_399_999),
                    ("user.password_reset", ahora - 1000),
                    ("device.update", ahora - 2000),
                    ("desconocido_privado", ahora),
                    ("server.command", ahora + 1),
                ],
            )
        with (
            patch.object(seguridad, "BD", bd),
            patch.object(seguridad.time, "time_ns", return_value=ahora * 1_000_000),
        ):
            d = seguridad.admin()
        self.assertEqual(d["acciones"], 5)
        self.assertEqual(d["ultima"], ahora // 1000)
        self.assertEqual(d["ajustes"], 1)
        self.assertEqual(d["ajustes_24h"], 0)
        self.assertEqual(sum(d[k + "_24h"] for k in a.ADMIN), 4)
        self.assertEqual([d[k] for k in ("bajas", "claves", "dispositivos", "otros")], [1] * 4)
        self.assertEqual(set(d), set(a.SEGURIDAD["rd_admin"]))

    def test_eventos_admin_sin_repetir_el_historico(self):
        for t, d in [
            (60, {"acciones": 5}),
            (120, dict(ajustes=3, bajas=2, claves=0)),
            (180, dict(ajustes=4, bajas=3, claves=1)),
            (240, dict(ajustes=4, bajas=3, claves=1)),
            (300, dict(ajustes=0, bajas=0, claves=0)),
        ]:
            a.eventos(self.base, {"rd_admin": d}, t, "rustdesk")
        eventos = (self.base / "eventos/rustdesk.log").read_text()
        self.assertEqual(eventos.count("incremento_"), 3)
        for k in ["info incremento_ajustes", "aviso incremento_bajas", "aviso incremento_claves"]:
            self.assertIn("180 rd_admin " + k, eventos)
        self.assertNotIn("120 rd_admin", eventos)

    def test_paneles_08b(self):
        panels = {p["id"]: p for p in vistas.seguridad().d["panels"]}
        self.assertEqual(set(panels), set(range(1, 22)))
        for k in (9, 10):
            self.assertIn("paq/min", panels[k]["fieldConfig"]["defaults"]["unit"])
            for t in panels[k]["targets"]:
                self.assertIn("60 * sum(", t["expr"])
                self.assertIn("[5m]", t["expr"])
        self.assertEqual(panels[12]["type"], "bargauge")
        self.assertEqual(panels[16]["type"], "logs")
        self.assertEqual(len(panels[21]["targets"]), len(a.ADMIN))

    def test_contadores(self):
        def regla(clave, puerto):
            return {
                "rule": {
                    "chain": "prueba",
                    "expr": [
                        {
                            "match": {
                                "left": {"payload": {"field": "dport", "protocol": clave}},
                                "right": puerto,
                            }
                        },
                        {"counter": {"packets": 1}},
                        {"accept": None},
                    ],
                }
            }

        cfg = dict(cadena="prueba", tcp=[10000, 10002], udp=10001)
        reglas = {
            "nftables": [
                regla("tcp", 80),
                regla("tcp", 443),
                regla("tcp", {"range": cfg["tcp"]}),
                regla("udp", cfg["udp"]),
                {
                    "rule": {
                        "chain": "prueba",
                        "expr": [{"counter": {"packets": 2}}, {"drop": None}],
                    }
                },
            ]
        }
        self.assertEqual(
            cortafuegos.leer(reglas, cfg), dict(web=1, tls=1, tcp=1, udp=1, descartados=2)
        )
        reglas["nftables"].append(regla("tcp", 443))
        with self.assertRaises(ValueError):
            cortafuegos.leer(reglas, cfg)
        reglas["nftables"] = reglas["nftables"][:-2]
        with self.assertRaises(ValueError):
            cortafuegos.leer(reglas, cfg)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for k in ("salida", "estado", "eventos"):
            (self.base / k).mkdir()

    def test_presupuesto(self):
        total = "".join(a.render(m, ceros(m), 1) for m in a.CONTRATO)
        self.assertEqual(len(total.splitlines()), 347)
        actual = ceros("rustdesk")
        anterior = a.render("rustdesk", actual, 1)
        actual["nginx"].update(dict.fromkeys(a.CAMPOS_2XX, 0))
        nuevo = a.render("rustdesk", actual, 1)
        self.assertEqual(len(nuevo.splitlines()) - len(anterior.splitlines()), 4)
        for campo in a.CAMPOS_2XX:
            self.assertIn(f'campo="{campo}"', nuevo)
            del actual["nginx"][campo]
            with self.assertRaises(ValueError):
                a.render("rustdesk", actual, 1)
            actual["nginx"][campo] = 0
        self.assertEqual(total.count("homelab_app_success{"), 36)
        self.assertEqual(total.count("bucket{"), 2 * len(a.CORTES))
        self.assertIn("== 36)", (STACK / "propuestas/alertas.yaml").read_text())
        self.assertIn("sample_limit: 416", (STACK / "colectores/apps-local.yaml").read_text())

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

    def test_inventario_proxy(self):
        archivo = STACK / "colectores/eventos/proxy.alloy"
        aliases = re.findall(r"http_\(([^)]+)\)", archivo.read_text())
        self.assertEqual(aliases, ["|".join(a.PROXY)])
        hosts = {k + ".invalid": k for k in a.PROXY}
        muestra = b'caddy_http_request_duration_seconds_count{handler="subroute",host="retirado.invalid",code="502"} 1\n'
        self.assertEqual(fuentes.proxy(muestra, hosts), ceros("caddy"))
        with self.assertRaises(ValueError):
            fuentes.proxy(muestra, {**hosts, "retirado.invalid": "retirado"})
        with self.assertRaises(ValueError):
            a.render("apps", {**ceros("apps"), "retirado": None}, 60)

    def test_http_y_eventos(self):
        hosts = {k + ".invalid": k for k in a.PROXY}
        txt = b'caddy_http_request_duration_seconds_count{handler="subroute",host="grafana.invalid",code="502",method="GET"} 2\n'
        r = fuentes.proxy(
            txt + txt.replace(b"subroute", b"reverse_proxy") + txt.replace(b"grafana", b"otro"),
            hosts,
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

    def test_tiempos(self):
        def muestra(k, code, n):
            return (
                f'caddy_http_{k}{{handler="subroute",host="grafana.invalid",code="{code}"}} {n}\n'
            )

        txt = "".join(
            muestra("request_duration_seconds_count", code, 1)
            + muestra("request_duration_seconds_sum", code, t)
            + muestra("response_duration_seconds_count", code, 1)
            + muestra("response_duration_seconds_sum", code, 0.125)
            for code, t in [(200, 1), (101, 50), (206, 5)]
        )
        r = fuentes.proxy(txt.encode(), {k + ".invalid": k for k in a.PROXY})
        self.assertEqual(
            [r["caddy"][k + "_s"] for k in ("normal", "cambio", "parcial")], [1, 50, 5]
        )
        self.assertEqual(r["http_grafana"]["respuestas"], 3)
        self.assertEqual(r["http_grafana"]["primero"], 0.375)
        self.assertEqual(r["http_grafana"]["c2"], 2)

    def test_auditoria(self):
        raw = b'rdpanel_auth_login_attempts_total{result="failure"} 3\nrdpanel_auth_api_token_requests_total{result="success"} 4\nrdpanel_audit_events_total{result="stored",type="conn"} 7\n'
        with self.assertRaises(ValueError):
            seguridad.panel(b"")
        d = ceros("rustdesk")
        motor = self.base / "estado/rustdesk.json"
        motor.write_text("{}")
        a.eventos(self.base, d, 60, "rustdesk")
        d["rd_panel"] = seguridad.panel(raw)
        self.assertEqual(d["rd_panel"]["conexiones"], 7)
        self.assertEqual(d["rd_panel"]["tokens_fallidos"], 0)
        for t in (120, 180):
            a.eventos(self.base, d, t, "rustdesk")
        a.eventos(self.base, ceros("rustdesk"), 240, "rustdesk")
        self.assertEqual(motor.read_text(), "{}")
        logs = (self.base / "eventos/rustdesk.log").read_text()
        self.assertEqual(logs.count("incremento_fallos"), 1)
        self.assertEqual(logs.count("incremento_conexiones"), 1)

    def test_tipos_nginx(self):
        f = self.base / "homelab.log"
        with patch.object(seguridad, "NGINX", f):
            previo = ceros("rustdesk")["nginx"]
            previo["c2"] = 110
            estado = {"total": previo}
            f.write_text("0 443 200 1 4 0.1 -\n" + "".join(
                f"1 443 {codigo} 1 4 0.1 - - {tipo} 1\n"
                for codigo, tipo in [(204, "api"), (200, "html"), (200, "estaticos"),
                                     (206, "estaticos"), (200, "otros"), (200, "extra"),
                                     (401, "api"), (404, "html"), (502, "-")]
            ))
            for _ in range(2):
                seguridad.nginx(estado)
            total = estado["total"]
            self.assertEqual(total["c2"], 117)
            self.assertEqual([total[k] for k in a.CAMPOS_2XX], [1, 1, 2, 3])
            self.assertEqual(total["truncado"], 0)
            self.assertEqual(total["c4"], 2)

    def test_rotacion_nginx(self):
        f = self.base / "homelab.log"
        with patch.object(seguridad, "NGINX", f):
            r = {}
            f.write_bytes(b"0 443 401 20 30 1.2 0.1\n1 80 404")
            seguridad.nginx(r)
            with f.open("ab") as out:
                out.write(b" 1 4 0.01 -\n")
            f.rename(f.with_suffix(".log.1"))
            f.write_text("2 443 503 2 3 0.5 -\nincorrecto\n")
            for _ in range(2):
                seguridad.nginx(r)
            self.assertEqual(
                [
                    r["total"][k]
                    for k in (
                        "http",
                        "https",
                        "c4",
                        "c5",
                        "ausente",
                        "truncado",
                        "upstream",
                        "ttfb",
                    )
                ],
                [1, 2, 2, 1, 1, 1, 1, 0.1],
            )

    def test_resumen(self):
        n = iter([10, 20])
        with (
            patch.object(fuentes, "CACHE", self.base),
            patch.object(fuentes.time, "time", side_effect=[60, 300, 360]),
        ):
            self.assertEqual(
                [
                    fuentes.diferir("vaultwarden", lambda: dict(adjuntos=next(n)))["adjuntos"]
                    for _ in range(3)
                ],
                [10, 10, 20],
            )

    def test_investigacion(self):
        v = vistas.registro_rd(True, "https://panel.example").d
        self.assertEqual(
            [x["url"] for x in v["links"][-2:]],
            ["https://panel.example/audit?tab=logins", "https://panel.example/audit?tab=admin"],
        )
        self.assertTrue(all(not x["includeVars"] for x in v["links"][-2:]))
        self.assertEqual(v["templating"]["list"][-1]["name"], "pais")
        for panel in v["panels"][1:]:
            expr = panel["targets"][0]["expr"]
            for texto in (
                'aplicacion="rd_actividad"',
                "ip=<ip>",
                "<orden>",
                "pais=<pais>",
                "motivo=<motivo>",
                'formato="original"',
                "mensaje_original=<mensaje_original>",
                "${origen:regex}",
                "${pais:regex}",
            ):
                self.assertIn(texto, expr)
            if panel["type"] == "stat":
                self.assertIn("keep nivel", expr)
        indicadores = [p for p in v["panels"] if p["type"] == "stat"]
        self.assertEqual(len(indicadores), 6)
        self.assertIn('categoria="Acceso"', indicadores[1]["targets"][0]["expr"])
        self.assertIn('mensaje=~"HTTP 401 .*"', indicadores[3]["targets"][0]["expr"])
        for vista in (v, vistas.registro_rd().d):
            (registro,) = [p for p in vista["panels"] if p["type"] == "logs"]
            self.assertEqual(registro["options"]["sortOrder"], "Descending")
            consulta = registro["targets"][0]["expr"].split(" | line_format ")[0]
            total = vista["panels"][1]["targets"][0]["expr"]
            self.assertIn("count_over_time(" + consulta + " | keep nivel", total)
        with self.assertRaises(ValueError):
            vistas.registro_rd(True, "https://panel.example/privado")
        self.assertNotIn("rd_actividad", str(vistas.registro_rd().d))

    def test_recuento_nginx_sin_extrapolar(self):
        paneles = vistas.nginx().d["panels"]
        consultas = [
            t["expr"]
            for p in paneles
            if "5 min" in p["title"] or p["title"] == "Integridad del registro"
            for t in p["targets"]
        ]
        self.assertEqual(len(consultas), 18)
        for q in consultas:
            self.assertNotIn("increase(", q)
            self.assertIn("offset 5m", q)
            self.assertIn("count_over_time(", q)
            self.assertIn("resets(", q)
            self.assertIn("changes(", q)
            self.assertIn(vistas.FRESCO, q)

    def test_gravedad_solo_en_el_registro(self):
        for generar in (vistas.seguridad, vistas.nginx, vistas.registro_rd, vistas.logs):
            vista = generar().d
            registros = [p for p in vista["panels"] if p["type"] == "logs"]
            self.assertEqual(len(registros), 1)
            for panel in vista["panels"]:
                for consulta in panel.get("targets", []):
                    expr = consulta["expr"]
                    if panel["type"] != "logs":
                        self.assertNotIn(r"\033", expr)
                        continue
                    filtro, formato = expr.split(" | line_format ")
                    self.assertNotIn(r"\033", filtro)
                    for color, nivel in [
                        (34, "INFO"),
                        (33, "AVISO"),
                        (31, "ERROR"),
                        (31, "ALTO"),
                        (31, "CRÍTICO"),
                    ]:
                        self.assertIn(rf"\033[1;{color}m{nivel}\033[0m", formato)

    def test_vistas(self):
        (self.base / "red.json").write_text('{"links":[]}')
        (self.base / "rustdesk.json").write_text('{"links":[]}')
        for _ in range(2):
            vistas.generar(self.base)
        self.assertEqual(len(json.loads((self.base / "red.json").read_text())["links"]), 2)
        self.assertEqual(len(list(self.base.glob("*.json"))), 13)
        self.assertEqual(len(json.loads((self.base / "rustdesk.json").read_text())["links"]), 4)
        self.assertEqual(
            vistas.logs().d["templating"]["list"][0]["query"].split(","),
            ["caddy"] + ["http_" + k for k in a.PROXY] + list(a.SEGURIDAD),
        )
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
        self.assertIn(
            "vista?${__url_time_range}&var-servicio=", (self.base / "proxy.json").read_text()
        )


if __name__ == "__main__":
    unittest.main()

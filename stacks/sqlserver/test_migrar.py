"""Verifica el modelo real de Compose con inventario ficticio y sin abrir una base."""
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import migrar as m


class Modelo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stack = Path(tmp.name) / "stack"
        imagen = next(l.split()[1] for l in (m.BASE / "compose.yaml").read_text().splitlines()
                      if l.strip().startswith("image:"))
        self.info = {
            "Image": imagen.split("@")[1], "Id": "a" * 64,
            "Config": {"Hostname": "a" * 12, "Env": ["ACCEPT_EULA=Y", "MSSQL_PID=Developer",
                       "MSSQL_SA_PASSWORD=Example$7%Sandbox", "PATH=demo"], "WorkingDir": ""},
            "HostConfig": {
                "NetworkMode": "bridge", "RestartPolicy": {"Name": "unless-stopped"},
                "AutoRemove": False, "Privileged": False, "Memory": 0, "CapAdd": None,
                "SecurityOpt": None, "ExtraHosts": None, "Ulimits": None,
                "LogConfig": {"Type": "json-file", "Config": {}},
                "PortBindings": {"1433/tcp": [{"HostIp": "", "HostPort": "1433"}]}},
            "Mounts": [{"Type": "volume", "Name": "demo", "RW": True,
                        "Destination": m.DATA, "Driver": "local"}]}
        self.real = m.docker

    def simular(self, *args, **kwargs):
        if args[0] == "compose":
            self.assertIn("config", args)
            texto = self.real(*args, **kwargs)
            self.servicio = json.loads(texto)["services"]["database"]
            return texto
        if args[0] == "ps" and "volume=demo" in args:
            return self.info["Id"]
        if args[0] == "image":
            return json.dumps([{"Id": self.info["Image"], "Config": {"Env": ["PATH=demo"]}}])
        self.assertIn(args[0], ("ps", "diff"))
        return ""

    def preparar(self):
        with patch.object(m, "docker", side_effect=self.simular):
            m.preparar(self.info, "instancia", "demo", self.stack, "sqlserver")

    def test_red_actual(self):
        self.preparar()
        puerto, = self.servicio["ports"]
        self.assertFalse(puerto.get("host_ip"))
        self.assertEqual(puerto["published"], "1433")
        self.assertEqual(self.servicio["network_mode"], "bridge")
        self.assertEqual(self.servicio["hostname"], self.info["Config"]["Hostname"])
        self.assertEqual(self.servicio["container_name"], "instancia")

    def test_loopback(self):
        self.info["HostConfig"]["PortBindings"]["1433/tcp"][0]["HostIp"] = "127.0.0.1"
        self.preparar()
        self.assertEqual(self.servicio["ports"][0]["host_ip"], "127.0.0.1")

    def test_otra_imagen(self):
        self.info["Image"] = "sha256:" + "b" * 64
        with self.assertRaisesRegex(ValueError, "Imagen"):
            self.preparar()

    def test_otro_volumen(self):
        self.info["Mounts"][0]["Name"] = "distinto"
        with self.assertRaisesRegex(ValueError, "volumen"):
            self.preparar()

    def test_sin_licencia(self):
        self.info["Config"]["Env"][0] = "ACCEPT_EULA="
        with self.assertRaisesRegex(ValueError, "Developer"):
            self.preparar()

    def test_politica_no_compatible(self):
        self.info["HostConfig"]["Privileged"] = True
        with self.assertRaisesRegex(ValueError, "independiente"):
            self.preparar()


class Recuperacion(unittest.TestCase):
    def test_interrupciones(self):
        for fallo in ("sesiones", "en_frio", "restaurar", "crear", "validar", "arranque"):
            with self.subTest(fallo=fallo), ExitStack() as pila:
                base = Path(pila.enter_context(tempfile.TemporaryDirectory()))
                nombres = {"origen": "motor"}
                activos = {"origen"}
                acciones = []

                def comprobar(etapa):
                    if fallo == etapa:
                        raise RuntimeError("interrupción")

                def ver(nombre):
                    ident = next(i for i, n in nombres.items() if nombre in (n, i))
                    return {"Id": ident, "State": {"Running": ident in activos,
                            "OOMKilled": False, "ExitCode": 0},
                            "Config": {"Labels": {"com.docker.compose.project": "demo"}}}

                def simular(*args, **kwargs):
                    acciones.append(args[0])
                    if args[0] == "context":
                        return "unix:///var/run/docker.sock"
                    if args[0] == "ps":
                        if "name=^/motor$" in args:
                            return "nuevo" if "motor" in nombres.values() else ""
                        return next(iter(activos), "") if "volume=datos" in args else ""
                    if args[0] in ("update", "exec"):
                        return ""
                    if args[0] == "wait":
                        activos.remove(args[-1])
                        return "0"
                    elif args[0] == "rename":
                        nombres[args[1]] = args[2]
                    elif args[0] == "start":
                        self.assertFalse(activos)
                        activos.add(args[1])
                    elif args[:2] == ("compose", "create"):
                        comprobar("crear")
                        nombres["nuevo"] = "motor"
                    elif args[:2] == ("compose", "start"):
                        self.assertFalse(activos)
                        activos.add("nuevo")
                        comprobar("arranque")
                    else:
                        self.fail("Acción inesperada")

                def consulta(_, texto, **kwargs):
                    if texto == m.LIBRE:
                        comprobar("sesiones")
                    return "ok"

                for nombre, funcion in {
                    "docker": simular, "inspeccion": ver, "consulta": consulta,
                    "inventario": lambda *_: "prueba", "resumen": lambda *_: "firma",
                    "preparar": lambda *_: (["compose"], "imagen"),
                    "copia": lambda *_: "fichero", "disponible": lambda *_: None,
                    "en_frio": lambda *_: comprobar("en_frio"),
                    "restaurar": lambda *_: comprobar("restaurar"),
                    "validar_contenedor": lambda *a, **k: comprobar("validar"),
                }.items():
                    pila.enter_context(patch.object(m, nombre, funcion))
                pila.enter_context(patch.dict("os.environ", {}, clear=True))
                pila.enter_context(redirect_stdout(io.StringIO()))
                with self.assertRaisesRegex(RuntimeError, "interrupción"):
                    m.migrar("motor", "datos", base / "stack", base / "reserva", "demo")
                self.assertEqual(activos, {"origen"})
                self.assertEqual(nombres["origen"], "motor")
                if fallo == "sesiones":
                    self.assertNotIn("update", acciones)


if __name__ == "__main__":
    unittest.main()

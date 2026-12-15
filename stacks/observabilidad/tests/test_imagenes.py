"""Contraste de imágenes con muestras locales sin credenciales ni daemon."""

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import contrastar_imagenes as contraste
import inventario_compose as git

from colectores import imagenes
from propuestas.fase_docker import BASE, preparar, versiones

DIGEST = "sha256:" + "b" * 64
IMAGEN = "sha256:" + "a" * 64
DECLARADA = {
    "plantilla": "compose.yaml",
    "etiqueta": "1",
    "proyecto": "ejemplo",
    "servicio": "web",
    "imagen": "repositorio/app",
    "digest": DIGEST,
    "origen": "imagen",
}
REAL = {
    "proyecto": "ejemplo",
    "servicio": "web",
    "imagen_id": IMAGEN,
    "referencias": ["repositorio/app@" + DIGEST],
}


class Inventario(unittest.TestCase):
    def test_digest(self):
        for datos, esperado in (
            (REAL, "digest coincidente"),
            (dict(REAL, referencias=[]), "pendiente de verificar"),
            (dict(REAL, referencias=["otra/app@" + DIGEST]), "pendiente de verificar"),
            (dict(REAL, referencias=["repositorio/app@" + IMAGEN]), "pendiente de verificar"),
            (dict(REAL, servicio="otro"), "sin correspondencia"),
        ):
            self.assertEqual(contraste.comparar(datos, [DECLARADA])[0], esperado)

    def test_independiente(self):
        suelto = dict(REAL, proyecto="", servicio="")
        self.assertEqual(contraste.comparar(suelto, [DECLARADA])[0], "digest coincidente")
        self.assertEqual(contraste.comparar(suelto, [DECLARADA] * 2)[0], "ambiguo")

    def test_local(self):
        base = dict(DECLARADA, origen="base de construcción local")
        self.assertEqual(contraste.comparar(REAL, [base])[0], "construcción local")

    def test_plantillas(self):
        yaml = (
            """name: prueba
services:
  uno: &web
    image: ${IMAGEN:-app:1@"""
            + DIGEST
            + """}
  dos:
    <<: *web
    depends_on: [uno]
  tres:
    build: ./app
"""
        )
        uno, dos, tres = git.filas("compose.yaml", yaml, lambda p: "FROM app:2@" + DIGEST)
        self.assertEqual(uno[3:7], ("imagen predeterminada", "app", "1", DIGEST))
        self.assertEqual(dos[-1], "uno")
        self.assertEqual(tres[3:6], ("base de construcción local", "app", "2"))

    def test_proyeccion(self):
        self.assertNotIn(".Env", imagenes.CONTENEDOR)
        self.assertNotIn(".Env", imagenes.IMAGEN)
        ids = ["c" * 64, "d" * 64]
        filas = [
            json.dumps(
                [
                    i,
                    IMAGEN,
                    "app:1",
                    "fecha",
                    "running",
                    "inicio",
                    0,
                    None,
                    0,
                    0,
                    0,
                    0,
                    None,
                    None,
                    None,
                    None,
                ]
            )
            for i in ids
        ]
        with patch.object(
            imagenes,
            "cli",
            side_effect=[ids, filas, [json.dumps([IMAGEN, "fecha", None, "linux", "amd64", None])]],
        ) as cli:
            datos = imagenes.leer()["contenedores"]
            self.assertEqual(len(datos), 2)
            self.assertEqual(cli.call_count, 3)
            self.assertFalse(datos[0]["version_oci"])
            self.assertNotIn(ids[0], str(datos))

    def test_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "prueba.json"
            src.write_text(json.dumps({"fecha": "fecha", "contenedores": [dict(REAL, version_oci="=1+1")]}))
            salida = io.StringIO()
            contraste.escribir([DECLARADA], [src], salida)
            self.assertIn("'=1+1", salida.getvalue())

    def test_separacion(self):
        origen = BASE / "grafana/dashboards"
        for lista in ([], ["a", "a"], ["motor|otro"]):
            with self.assertRaises(ValueError):
                preparar(origen, lista)
        vistas = preparar(origen, ["uno", "dos"])
        self.assertEqual(vistas["docker"]["title"], "04 · Docker")
        self.assertEqual(vistas["debian"]["title"], "03b · VM Debian")
        vistas["docker"]["panels"].append(versiones(BASE / "tests/imagenes.example.csv"))
        for d in vistas.values():
            celdas, ids = set(), set()
            for p in d["panels"]:
                self.assertNotIn(p["id"], ids)
                ids.add(p["id"])
                g = p["gridPos"]
                for x in range(g["x"], g["x"] + g["w"]):
                    self.assertLess(x, 24)
                    for y in range(g["y"], g["y"] + g["h"]):
                        self.assertNotIn((x, y), celdas)
                        celdas.add((x, y))


if __name__ == "__main__":
    unittest.main()

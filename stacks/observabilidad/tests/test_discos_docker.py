"""Comprueba el desglose de las tres vistas con el catálogo de ejemplo."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class PanelesDisco(unittest.TestCase):
    def test_vistas(self):
        base = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            lote = Path(tmp)
            for f in [*(base / "grafana/dashboards").glob("*.json"), base / "opcionales/motores.json"]:
                shutil.copyfile(f, lote / f.name)
            for programa, args in (
                ("activar_kuma", ["--salida", tmp]),
                ("fase_docker", [tmp, "aplicaciones", "identidad", "metricas", "remoto", "datos",
                                 "--invitados", "tests/invitados.example.json",
                                 "--contraste", "tests/imagenes.example.csv"]),
                ("centro_docker", [tmp, "tests/proyectos.example.json"]),
            ):
                subprocess.run([sys.executable, "-B", f"propuestas/{programa}.py", *args],
                               cwd=base, check=True)
            for nombre in ("docker", "motores", "contenedor"):
                paneles = json.loads((lote / f"{nombre}.json").read_text())["panels"]
                por_id = {p["id"]: p for p in paneles}
                self.assertEqual(len(paneles), len(por_id))
                ocupadas = set()
                for p in paneles:
                    g = p["gridPos"]
                    celdas = {(g["x"]+x, g["y"]+y) for x in range(g["w"]) for y in range(g["h"])}
                    self.assertTrue(ocupadas.isdisjoint(celdas), (nombre, p["id"]))
                    ocupadas.update(celdas)
                for i, disco in enumerate(("nvme", "hdd")):
                    pares = [(206, 207+i)] if nombre == "contenedor" else [(134, 160+2*i), (135, 161+2*i)]
                    for total, parcial in pares:
                        for t, d in zip(por_id[total]["targets"], por_id[parcial]["targets"], strict=True):
                            self.assertIn(f"homelab_docker_{disco}_", d["expr"])
                            self.assertEqual(t["expr"], d["expr"].replace(f"docker_{disco}_", "docker_"))
                            self.assertEqual(t["legendFormat"], d["legendFormat"])


if __name__ == "__main__":
    unittest.main()

import unittest

from copias import generar


class Copias(unittest.TestCase):
    def reporte(self, **campos):
        datos = {"captura": 90, "activa": 1, **campos}
        return generar("pve", datos, 100)

    def test_sin_historial(self):
        muestras = self.reporte(activa=0)
        self.assertIn('schedule_enabled{servicio="pve"} 0', muestras)
        self.assertNotIn("success", muestras)

    def test_fichero_no_implica_exito(self):
        self.assertNotIn("success", self.reporte(fin=80, salida=0, bytes=1234))

    def test_fallo_conserva_exito_anterior(self):
        for salida, integridad in [(1, 1), (0, 0)]:
            muestras = self.reporte(fin=80, salida=salida, integridad=integridad, exito_anterior=30)
            self.assertIn('verified_success{servicio="pve"} 0', muestras)
            self.assertIn('success_timestamp_seconds{servicio="pve"} 30', muestras)

    def test_exito(self):
        muestras = self.reporte(fin=80, salida=0, integridad=1, exito_anterior=30)
        self.assertIn('verified_success{servicio="pve"} 1', muestras)
        self.assertIn('success_timestamp_seconds{servicio="pve"} 80', muestras)
        self.assertNotIn("restore_test", muestras)

    def test_descarta_inconsistencias(self):
        for campos in [dict(captura=101), dict(fin=97, salida=0), dict(activa=True),
                       dict(duracion=1), dict(extra="privado"), dict(retencion_dias=-1)]:
            with self.assertRaises((ValueError, KeyError)):
                self.reporte(**campos)
        with self.assertRaises(ValueError):
            generar('pve"}', {"captura": 80, "activa": 1}, 100)


if __name__ == "__main__":
    unittest.main()

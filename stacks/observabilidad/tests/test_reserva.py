"""Contraste de estados del lector Docker con y sin una reserva de reversión."""
import unittest

from pilotos import check, validar_reserva


class Reserva(unittest.TestCase):
    def test_sin_reserva(self):
        validar_reserva([2, 1, 0, 0, 0, 0, 0], 0, [0, 0, 1], False)

    def test_reserva_detenida(self):
        validar_reserva([2, 1, 0, 0, 0, 0, 0], 1, [0, 1], True)

    def test_excepcion_limitada(self):
        for estados, desconocidos, replicas, reserva in [
            ([0, 2, 0, 0, 0, 0, 0], 1, [1], True),
            ([1, 1, 0, 0, 0, 0, 0], 1, [0], True),
            ([1, 1, 0, 0, 0, 0, 0], 1, [1], False),
            ([2, 1, 0, 0, 0, 0, 0], 2, [1], True),
            ([0, 1, 0, 0, 0, 0, 0], 0, [1], True),
            ([1, 1, 0, 0, 0, 0, 0], 1, [9], True),
        ]:
            with self.subTest(estados=estados, replicas=replicas), self.assertRaises(ValueError):
                validar_reserva(estados, desconocidos, replicas, reserva)

    def test_motor_explicito(self):
        with self.assertRaisesRegex(ValueError, 'expresamente'):
            check('motores', {}, True, docker_local=True, reserva=True)


if __name__ == '__main__':
    unittest.main()

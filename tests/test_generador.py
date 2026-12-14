import os, sys, unittest
from datetime import datetime
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import eventos


class TestGenerador(unittest.TestCase):
    def test_determinista_y_valido(self):
        ahora = datetime(2026, 1, 15)
        a = list(eventos.generar_eventos(50, 7, 1, ahora))
        b = list(eventos.generar_eventos(50, 7, 1, ahora))
        self.assertEqual(a, b)
        self.assertTrue(all(e["usuario_id"] <= 50 for e in a))
        self.assertTrue(any(e["evento"] == "compra" for e in eventos.generar_eventos(500, 7, 1, ahora)))


if __name__ == "__main__":
    unittest.main()

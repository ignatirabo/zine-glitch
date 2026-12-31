import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from zine_glitch import _guardar, _jpeg, glitch


class Pruebas(unittest.TestCase):
    def test_trama_del_cielo(self):
        # Canal rojo de 16 píxeles contiguos del cielo gris del zine.
        referencia = [146, 190, 119, 150, 128, 168, 116, 154,
                      129, 167, 115, 155, 133, 164, 93, 137]
        par = np.array([[255, 28, 255], [28, 255, 28]], dtype=np.uint8)
        fila = np.asarray(_jpeg(np.tile(par, (32, 32, 1))))[5, 16:32, 0]
        np.testing.assert_allclose(fila, referencia, atol=4)

    def test_degradado(self):
        original = Image.linear_gradient("L")
        a = glitch(original)
        self.assertEqual(a.tobytes(), glitch(original).tobytes())
        self.assertNotEqual(a.tobytes(), glitch(original, semilla=1).tobytes())
        self.assertNotEqual(a.tobytes(), glitch(original, periodo=12).tobytes())
        self.assertGreater(np.asarray(a.convert("YCbCr"))[:, :, 1:].std(), 5)

    def test_tamanos_y_transparencia(self):
        for tam in [(1, 1), (301, 225), (2, 17), (998, 501)]:
            imagen = Image.new("RGBA", tam, (0, 0, 0, 0))
            salida = glitch(imagen)
            self.assertEqual(salida.size, tam)
            self.assertEqual(salida.getextrema(), ((255, 255),) * 3)

    def test_orientacion(self):
        imagen = Image.new("RGB", (117, 43))
        imagen.getexif()[274] = 6
        self.assertEqual(glitch(imagen).size, (43, 117))

    def test_no_reemplaza_archivos(self):
        with tempfile.TemporaryDirectory() as tmp:
            fuente = Path(tmp) / "foto.png"
            foto = Image.linear_gradient("L")
            foto.save(fuente)
            original = fuente.read_bytes()
            salida = glitch(foto)
            a = _guardar(salida, fuente, None)
            b = _guardar(salida, fuente, None)
            self.assertNotEqual(a, b)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with self.assertRaises(ValueError):
                _guardar(salida, fuente, fuente)
            self.assertEqual(fuente.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()

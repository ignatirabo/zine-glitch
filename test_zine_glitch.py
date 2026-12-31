import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from zine_glitch import _jpeg, _save, glitch, main


class TestZineGlitch(unittest.TestCase):
    def test_sky_pattern(self):
        # Red channel of 16 adjacent pixels in the gray sky of the zine.
        reference = [146, 190, 119, 150, 128, 168, 116, 154,
                     129, 167, 115, 155, 133, 164, 93, 137]
        pair = np.array([[255, 28, 255], [28, 255, 28]], dtype=np.uint8)
        row = np.asarray(_jpeg(np.tile(pair, (32, 32, 1))))[5, 16:32, 0]
        np.testing.assert_allclose(row, reference, atol=4)

    def test_gradient(self):
        original = Image.linear_gradient("L")
        a = glitch(original)
        self.assertEqual(a.tobytes(), glitch(original).tobytes())
        self.assertNotEqual(a.tobytes(), glitch(original, seed=1).tobytes())
        self.assertNotEqual(a.tobytes(), glitch(original, period=12).tobytes())
        self.assertGreater(np.asarray(a.convert("YCbCr"))[:, :, 1:].std(), 5)

    def test_dimensions_and_transparency(self):
        for size in [(1, 1), (301, 225), (2, 17), (998, 501)]:
            image = Image.new("RGBA", size, (0, 0, 0, 0))
            output = glitch(image)
            self.assertEqual(output.size, size)
            self.assertEqual(output.getextrema(), ((255, 255),) * 3)

    def test_orientation(self):
        image = Image.new("RGB", (117, 43))
        image.getexif()[274] = 6
        self.assertEqual(glitch(image).size, (43, 117))

    def test_cli_options_and_spanish_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "photo.png"
            photo = Image.linear_gradient("L")
            photo.save(source)
            expected = glitch(photo, period=3, phase=0.25, seed=7)
            for output, flags in (
                ("fine.png", ["--period", "3", "--phase", "0.25", "--seed", "7", "--output"]),
                ("legacy.png", ["--periodo", "3", "--fase", "0.25", "--semilla", "7", "--salida"]),
            ):
                path = Path(tmp) / output
                args = ["zine_glitch.py", str(source), *flags, str(path)]
                with patch("sys.argv", args), redirect_stdout(io.StringIO()):
                    self.assertEqual(main(), 0)
                with Image.open(path) as result:
                    self.assertEqual(result.tobytes(), expected.tobytes())

    def test_does_not_overwrite_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "photo.png"
            photo = Image.linear_gradient("L")
            photo.save(source)
            original = source.read_bytes()
            output = glitch(photo)
            a = _save(output, source, None)
            b = _save(output, source, None)
            self.assertNotEqual(a, b)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            with self.assertRaises(ValueError):
                _save(output, source, source)
            self.assertEqual(source.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()

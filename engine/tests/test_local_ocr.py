import io
import os
import unittest

from deploy.vision_archive import check


class LocalOcrContract(unittest.TestCase):
    def test_rejects_empty_and_invalid(self):
        from radar.local_ocr import transcribe

        for raw in (b"", b"not-an-image", b"\x89PNG\r\n\x1a\n", None):
            with self.assertRaises((ValueError, TypeError)):
                transcribe(raw)

    def test_positive_synthetic_image(self):
        if os.environ.get("OCR_LIVE") != "1":
            self.skipTest("set OCR_LIVE=1 for live OCR")
        try:
            from PIL import Image, ImageDraw
        except ImportError:
            self.skipTest("Pillow not available")
        from radar.local_ocr import transcribe

        img = Image.new("RGB", (320, 80), "white")
        ImageDraw.Draw(img).text((10, 25), "KKN 2027", fill="black")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        self.assertIn("KKN", transcribe(buf.getvalue()))


class VisionCheckContract(unittest.TestCase):
    def test_shape_and_markdown(self):
        self.assertEqual(
            check({"pages": [{"page": 1, "md": " ok "}]}, [1]), [(1, "ok")]
        )
        for bad in (
            {},
            {"pages": [{"page": 1, "md": ""}]},
            {"pages": [{"page": 1, "md": "x\0y"}]},
            {"pages": [{"page": "1", "md": "x"}]},
            {"pages": [{"page": 2, "md": "x"}]},
        ):
            with self.assertRaises((ValueError, KeyError, TypeError)):
                check(bad, [1])

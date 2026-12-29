"""No services needed: python -m unittest test_wp_carousel_msg"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import wp_carousel_msg as w


class CarouselTest(unittest.TestCase):
    def cards(self, *names):
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(w, "PICTURES_DIR", Path(folder)), \
                patch.dict(os.environ, PUBLIC_BASE_URL="https://example.com/"):
            for name in names:
                (Path(folder) / name).touch()
            return w.villa_pictures_carousel_payload("123")["interactive"]["action"]["cards"]

    def test_only_pictures_in_order(self):
        links = [card["header"]["image"]["link"] for card in self.cards("b.webp", "a.JPG", "notes.txt")]
        self.assertEqual(links, [f"https://example.com/static/villa_pictures/{n}" for n in ("a.JPG", "b.webp")])

    def test_whatsapp_limits(self):
        self.assertEqual([c["card_index"] for c in self.cards(*(f"{n}.png" for n in range(12)))], list(range(10)))
        with self.assertRaises(ValueError):
            self.cards("a.png")


if __name__ == "__main__":
    unittest.main()

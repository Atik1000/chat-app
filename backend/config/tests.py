import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from config.media_storage import MediaStorageError, delete_media, public_media_url, save_media

BLOB_URL = "https://store.public.blob.vercel-storage.com/room_images/a.png"


class MediaStorageTests(SimpleTestCase):
    @override_settings(USE_VERCEL_BLOB=True)
    def test_blob_upload_and_delete(self):
        with patch("vercel.blob.sync.put_blob", return_value=SimpleNamespace(url=BLOB_URL)) as put, \
                patch("vercel.blob.sync.delete_blob") as delete:
            self.assertEqual(save_media("room_images", "a.png", b"x", "image/png"), BLOB_URL)
            put.assert_called_once_with("room_images/a.png", b"x", access="public", content_type="image/png")

            delete_media("room_images", "https://example.com/room_images/a.png")
            delete_media("room_images", BLOB_URL.replace("room_images", "whatsapp_media"))
            delete.assert_not_called()
            delete_media("room_images", BLOB_URL)
            delete.assert_called_once_with(BLOB_URL)

    @override_settings(USE_VERCEL_BLOB=True)
    def test_blob_failure_is_reported_as_unavailable(self):
        with patch("vercel.blob.sync.put_blob", side_effect=RuntimeError("down")), \
                self.assertLogs("whatsapp-bot", "ERROR"), self.assertRaises(MediaStorageError):
            save_media("room_images", "a.png", b"x")

    @override_settings(USE_VERCEL_BLOB=False, IS_VERCEL=True)
    def test_vercel_without_blob_store_is_rejected(self):
        with self.assertRaises(MediaStorageError):
            save_media("room_images", "a.png", b"x")

    def test_local_disk_round_trip_and_traversal(self):
        with tempfile.TemporaryDirectory() as root, \
                override_settings(MEDIA_ROOT=root, USE_VERCEL_BLOB=False, IS_VERCEL=False):
            outside = Path(root) / "keep.txt"
            outside.write_text("keep")
            url = save_media("room_images", "a.png", b"x")
            self.assertEqual(url, "/media/room_images/a.png")
            delete_media("room_images", "/media/room_images/../keep.txt")
            self.assertTrue(outside.exists())
            delete_media("room_images", url)
            self.assertFalse((Path(root) / "room_images" / "a.png").exists())

    @override_settings(PUBLIC_BASE_URL="https://example.com")
    def test_public_url(self):
        self.assertEqual(public_media_url("/media/x.png"), "https://example.com/media/x.png")
        self.assertEqual(public_media_url(BLOB_URL), BLOB_URL)

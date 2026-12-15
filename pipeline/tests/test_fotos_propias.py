"""Fotos de DeBilbao (pipeline/tools/fotos_propias.py). Sin red; con sips solo en macOS."""

import shutil
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline" / "tools"))
import fotos_propias as fp  # noqa: E402

# 80×40, orientación EXIF 6, GPS, XMP, IPTC, comentario y perfil ICC (Display P3).
WITH_GPS = (ROOT / "pipeline" / "tests" / "fixtures" / "fotos" / "con-gps.jpg").read_bytes()
UUID = "0f3c2a1b-1111-4222-8333-944455556666"
ATTACHMENT = f"https://github.com/user-attachments/assets/{UUID}"
S3 = f"https://{fp.S3_HOST}/1/2-{UUID}.jpg?X-Amz-Signature=abc"


def has_gps(jpeg: bytes) -> bool:
    """¿Lleva el EXIF el puntero al bloque GPS (etiqueta 0x8825 del IFD0)?"""
    at = jpeg.find(b"Exif\x00\x00")
    if at < 0:
        return False
    tiff = jpeg[at + 6:]
    order = "<" if tiff[:2] == b"II" else ">"
    (ifd,) = struct.unpack(order + "I", tiff[4:8])
    (count,) = struct.unpack(order + "H", tiff[ifd:ifd + 2])
    return any(struct.unpack(order + "H", tiff[ifd + 2 + 12 * i:ifd + 4 + 12 * i])[0] == 0x8825 for i in range(count))


def metadata_markers(jpeg: bytes) -> list[bytes]:
    found = [m for m in (b"Exif", b"http://ns.adobe.com/xap", b"Photoshop 3.0", b"comentario de prueba") if m in jpeg]
    return found + ([b"GPS"] if has_gps(jpeg) else [])


class MetadataTest(unittest.TestCase):
    def test_fixture_has_everything(self):
        self.assertEqual(metadata_markers(WITH_GPS),
                         [b"Exif", b"http://ns.adobe.com/xap", b"Photoshop 3.0", b"comentario de prueba", b"GPS"])
        self.assertEqual(fp.exif_orientation(WITH_GPS), 6)

    def test_strip_removes_exif_gps_xmp_iptc_and_comments(self):
        clean = fp.strip_metadata(WITH_GPS)
        self.assertEqual(metadata_markers(clean), [])
        self.assertIn(b"ICC_PROFILE\x00", clean)       # el perfil de color se queda
        self.assertIn(b"JFIF\x00", clean)
        self.assertEqual(fp.jpeg_size(clean), fp.jpeg_size(WITH_GPS))
        self.assertEqual(fp.jpeg_size(clean), (80, 40))
        self.assertTrue(clean.startswith(b"\xff\xd8") and clean.endswith(b"\xff\xd9"))
        self.assertEqual(fp.exif_orientation(clean), 1)

    def test_strip_drops_what_follows_the_image(self):
        clean = fp.strip_metadata(WITH_GPS + b"\xff\xd8 imagen extra (MPF) \xff\xd9")
        self.assertTrue(clean.endswith(b"\xff\xd9"))
        self.assertNotIn(b"imagen extra", clean)

    def test_not_a_jpeg(self):
        with self.assertRaises(fp.PhotoError):
            fp.strip_metadata(b"\x89PNG\r\n\x1a\n")

    def test_sniff(self):
        self.assertEqual(fp.sniff(WITH_GPS), "jpeg")
        self.assertEqual(fp.sniff(b"\x89PNG\r\n\x1a\n...."), "png")
        self.assertEqual(fp.sniff(b"\x00\x00\x00\x18ftypheic...."), "heic")
        self.assertIsNone(fp.sniff(b"<html>"))
        self.assertIsNone(fp.sniff(b"\x00\x00\x00\x18ftypisom"))   # vídeo MP4


class LinksTest(unittest.TestCase):
    def test_only_github_attachments(self):
        text = (f"![IMG_1]({ATTACHMENT})\n<img width=\"300\" src=\"{ATTACHMENT}\">\n"
                "![otra](https://example.com/foto.jpg) https://user-images.githubusercontent.com/1/abc.png "
                "https://github.com/user-attachments/assets/no-es-un-uuid")
        urls, others = fp.attachment_urls(text)
        self.assertEqual(urls, [ATTACHMENT, "https://user-images.githubusercontent.com/1/abc.png"])
        self.assertEqual(others, 2)

    def test_redirect_to_github_storage(self):
        answers = {ATTACHMENT: (S3, None), S3: (None, b"foto")}
        self.assertEqual(fp.download(ATTACHMENT, lambda url: answers[url]), b"foto")

    def test_redirect_elsewhere_is_refused(self):
        for target in ("https://example.com/x.jpg", "http://" + fp.S3_HOST + "/x", "https://evil.s3.amazonaws.com/x",
                       "https://githubusercontent.com.evil.example/x"):
            with self.subTest(target=target), self.assertRaisesRegex(fp.PhotoError, "fuera de GitHub"):
                fp.download(ATTACHMENT, lambda url, t=target: (t, None) if url == ATTACHMENT else (None, b"x"))

    def test_at_most_three_redirects(self):
        hops = [f"https://a{i}.githubusercontent.com/x" for i in range(5)]
        chain = {ATTACHMENT: hops[0], **{hops[i]: hops[i + 1] for i in range(4)}}
        with self.assertRaisesRegex(fp.PhotoError, "más de 3"):
            fp.download(ATTACHMENT, lambda url: (chain[url], None))

    def test_size_limit(self):
        with self.assertRaisesRegex(fp.PhotoError, "15 MB"):
            fp.download(ATTACHMENT, lambda url: (None, b"x" * (fp.MAX_BYTES + 1)))

    def test_other_urls_are_never_downloaded(self):
        with self.assertRaisesRegex(fp.PhotoError, "no es un adjunto"):
            fp.download("https://example.com/foto.jpg", lambda url: self.fail("no debe pedir nada"))


@unittest.skipUnless(shutil.which("sips"), "sips solo está en macOS")
class SipsTest(unittest.TestCase):
    def test_process_turns_and_strips(self):
        jpeg, width, height = fp.process(WITH_GPS)
        self.assertEqual((width, height), (40, 80))           # orientación 6: girada
        self.assertEqual(metadata_markers(jpeg), [])
        self.assertEqual(fp.exif_orientation(jpeg), 1)

    def test_not_an_image(self):
        with self.assertRaisesRegex(fp.PhotoError, "no es JPEG"):
            fp.process(b"<html>no</html>")


if __name__ == "__main__":
    unittest.main()

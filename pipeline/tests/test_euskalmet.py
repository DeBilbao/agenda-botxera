"""Firma RS256 sin dependencias, lectura del PEM y JWT de Euskalmet (SPECS §2.5)."""

import base64
import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import euskalmet  # noqa: E402
from euskalmet import (  # noqa: E402
    Client, EuskalmetError, KeyFormatError, NotFound, b64url, make_jwt,
    parse_private_key, sign_rs256,
)
import rfc7515_clave as rfc  # noqa: E402


def part(token: str, index: int) -> dict:
    raw = token.split(".")[index]
    return json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))


class SignatureTest(unittest.TestCase):
    def test_rfc7515_a2_signature(self):
        key = parse_private_key(rfc.PKCS8_PEM)
        self.assertEqual(b64url(sign_rs256(key, rfc.SIGNING_INPUT)), rfc.SIGNATURE)

    def test_signature_verifies_with_public_key(self):
        key = parse_private_key(rfc.PKCS1_PEM)
        sig = int.from_bytes(sign_rs256(key, b"hola"), "big")
        em = pow(sig, rfc.E, rfc.N).to_bytes(256, "big")
        self.assertTrue(em.startswith(b"\x00\x01\xff"))
        self.assertTrue(em.endswith(__import__("hashlib").sha256(b"hola").digest()))


class PemTest(unittest.TestCase):
    def test_pkcs1_and_pkcs8(self):
        for pem in (rfc.PKCS1_PEM, rfc.PKCS8_PEM):
            key = parse_private_key(pem)
            self.assertEqual((key.n, key.e, key.d), (rfc.N, rfc.E, rfc.D))

    def test_windows_line_endings_and_spaces(self):
        key = parse_private_key("  " + rfc.PKCS8_PEM.replace("\n", "\r\n"))
        self.assertEqual(key.n, rfc.N)

    def test_repr_hides_the_key(self):
        text = repr(parse_private_key(rfc.PKCS8_PEM))
        self.assertEqual(text, "RsaKey(2048 bits)")

    def test_rejected_keys_say_why_without_content(self):
        body = rfc.PKCS8_PEM.split("\n")[1]
        cases = {
            "encrypted": rfc.pem("ENCRYPTED PRIVATE KEY", b"\x30\x00"),
            "ec": rfc.pem("PRIVATE KEY", rfc.pkcs8_der(oid=bytes.fromhex("2a8648ce3d0201"))),
            "public": rfc.pem("PUBLIC KEY", b"\x30\x00"),
            "garbage": "-----BEGIN PRIVATE KEY-----\n¡no!\n-----END PRIVATE KEY-----",
            "cut": rfc.pem("PRIVATE KEY", rfc.pkcs8_der()[:300]),
            "empty": "",
            "legacy encrypted": rfc.PKCS1_PEM.replace(
                "-----\n", "-----\nProc-Type: 4,ENCRYPTED\nDEK-Info: AES-128-CBC,00\n\n", 1),
        }
        for name, pem in cases.items():
            with self.subTest(name), self.assertRaises(KeyFormatError) as ctx:
                parse_private_key(pem)
            self.assertNotIn(body[:20], str(ctx.exception))
            self.assertLess(len(str(ctx.exception)), 100)


class JwtTest(unittest.TestCase):
    FINGERPRINT = " 0123abcd\n4567ef \n"

    def test_claims(self):
        token = make_jwt(parse_private_key(rfc.PKCS8_PEM), self.FINGERPRINT, now=1_800_000_000)
        self.assertEqual(part(token, 0), {"alg": "RS256", "typ": "JWT"})
        self.assertEqual(part(token, 1), {
            "aud": "met01.apikey", "iss": "od00", "version": "1.0.0",
            "iat": 1_800_000_000, "exp": 1_800_003_600, "loginId": "0123abcd4567ef",
        })

    def test_signature_of_the_token(self):
        key = parse_private_key(rfc.PKCS8_PEM)
        token = make_jwt(key, "x", now=1)
        head, body, sig = token.split(".")
        self.assertEqual(sig, b64url(sign_rs256(key, f"{head}.{body}".encode())))

    def test_empty_fingerprint(self):
        with self.assertRaises(KeyFormatError):
            make_jwt(parse_private_key(rfc.PKCS8_PEM), " \n", now=1)


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class FetchTest(unittest.TestCase):
    def test_no_own_user_agent_and_bearer(self):
        seen = []

        def opener(request, timeout):
            seen.append(request)
            return FakeResponse(b"[]")

        euskalmet.http_fetcher("TOKEN", opener=opener)("/euskalmet/stations")
        request = seen[0]
        self.assertEqual(request.full_url, "https://api.euskadi.eus/euskalmet/stations")
        self.assertEqual(request.get_header("Authorization"), "Bearer TOKEN")
        self.assertIsNone(request.get_header("User-agent"))

    def test_errors_keep_only_the_api_code(self):
        def opener(status, body):
            def fail(request, timeout):
                raise urllib.error.HTTPError(request.full_url, status, "x", {}, io.BytesIO(body))
            return fail

        fetch = euskalmet.http_fetcher("SECRETO", opener=opener(403, b'{"code":"NULL_JWT_BEARER","message":"Bearer SECRETO"}'))
        with self.assertRaises(EuskalmetError) as ctx:
            fetch("/euskalmet/stations")
        self.assertEqual(str(ctx.exception), "HTTP 403 (NULL_JWT_BEARER) en /euskalmet/stations")
        with self.assertRaises(NotFound):
            euskalmet.http_fetcher("t", opener=opener(404, b"<html>"))("/x")

    def test_client_limit_and_each_path_once(self):
        calls = []

        def fetch(path):
            calls.append(path)
            if path == "/falla":
                raise NotFound("404")
            return b'{"ok": 1}'

        client = Client(fetch, limit=3)
        self.assertEqual(client.get("/a"), {"ok": 1})
        self.assertEqual(client.get("/a"), {"ok": 1})
        for _ in range(2):
            with self.assertRaises(NotFound):
                client.get("/falla")
        client.get("/b")
        with self.assertRaises(EuskalmetError):
            client.get("/c")
        self.assertEqual(calls, ["/a", "/falla", "/b"])

    def test_nothing_more_after_a_network_failure(self):
        calls = []

        def fetch(path):
            calls.append(path)
            raise euskalmet.Unreachable("sin respuesta")

        client = Client(fetch)
        for path in ("/a", "/b"):
            with self.assertRaises(euskalmet.Unreachable):
                client.get(path)
        self.assertEqual(calls, ["/a"])

    def test_latin1_json(self):
        self.assertEqual(euskalmet.decode('{"t": "Nuboso con lluvia débil"}'.encode("latin-1")),
                         {"t": "Nuboso con lluvia débil"})


if __name__ == "__main__":
    unittest.main()

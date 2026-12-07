import os
import ssl
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError

from pixel_forge import updates

FIXTURE = Path(__file__).parent / "fixtures/tls"


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/payload")
            self.end_headers()
            return
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"verified update data")

    def log_message(self, *args):
        pass


class UpdateTlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # This public test-only key protects no real service or user data.
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(FIXTURE / "localhost.pem", FIXTURE / "localhost-key.pem")
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.socket = context.wrap_socket(cls.server.socket, server_side=True)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.environment = patch.dict(
            os.environ,
            SSL_CERT_FILE=str(Path(self.temp.name) / "absent.pem"),
            SSL_CERT_DIR=str(Path(self.temp.name) / "absent-directory"),
            NO_PROXY="localhost,127.0.0.1",
            no_proxy="localhost,127.0.0.1",
        )
        self.environment.start()
        self.url = f"https://localhost:{self.server.server_port}"

    def tearDown(self):
        self.environment.stop()
        self.temp.cleanup()

    def test_bundled_roots_load_without_host_certificate_paths_and_verification_stays_on(self):
        context = updates.tls_context()
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertGreater(context.cert_store_stats()["x509_ca"], 0)

    def test_real_https_redirect_succeeds_using_explicit_bundle_without_host_roots(self):
        with patch.object(updates.certifi, "where", return_value=str(FIXTURE / "localhost.pem")):
            with updates.request(self.url + "/redirect") as response:
                self.assertEqual(response.read(), b"verified update data")
                self.assertEqual(response.url, self.url + "/payload")

    def test_untrusted_issuer_is_rejected(self):
        with self.assertRaises(URLError) as error:
            updates.request(self.url)
        self.assertIsInstance(error.exception.reason, ssl.SSLCertVerificationError)

    def test_wrong_hostname_is_rejected_even_for_trusted_issuer(self):
        with patch.object(updates.certifi, "where", return_value=str(FIXTURE / "localhost.pem")):
            with self.assertRaises(URLError) as error:
                updates.request(self.url.replace("localhost", "127.0.0.1"))
        self.assertIsInstance(error.exception.reason, ssl.SSLCertVerificationError)

    def test_missing_bundled_roots_fail_instead_of_disabling_verification(self):
        with patch.object(
            updates.certifi, "where", return_value=str(Path(self.temp.name) / "missing.pem")
        ):
            with self.assertRaises(FileNotFoundError):
                updates.request(self.url)

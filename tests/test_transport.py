import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


class DesktopSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        cls.proc = subprocess.Popen(
            [sys.executable, "run.py", "--demo", "--data", cls.folder.name],
            cwd=Path(__file__).resolve().parents[1],
            stdout=subprocess.PIPE,
            text=True,
        )
        cls.addClassCleanup(cls.stop)
        _, address = cls.proc.stdout.readline().strip().split(": ", 1)
        cls.origin, cls.token = address.split("/#session=")

    @classmethod
    def stop(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=10)
        cls.proc.stdout.close()

    def request(self, token=None, origin=None, host=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["X-Session"] = token
        if origin:
            headers["Origin"] = origin
        if host:
            headers["Host"] = host
        return urlopen(
            Request(self.origin + "/api/state", data=b"{}", headers=headers), timeout=8
        )

    def test_owner_link_and_headers(self):
        with self.request(self.token, self.origin) as res:
            self.assertIn("role", json.load(res))
            self.assertEqual(res.headers["Cache-Control"], "no-store")
            self.assertIn(
                "frame-ancestors 'none'", res.headers["Content-Security-Policy"]
            )

    def test_unauthorized_and_foreign_origins(self):
        for token, origin, host in [
            (None, None, None),
            (self.token, "https://other.example", None),
            (self.token, None, "other.example"),
        ]:
            with (
                self.subTest(origin=origin, host=host),
                self.assertRaises(HTTPError) as err,
            ):
                self.request(token, origin, host)
            self.assertEqual(err.exception.code, 403)
            err.exception.close()


class RoleBoundary(unittest.TestCase):
    def test_reader_cannot_manage_documents(self):
        import io
        import threading
        from contextlib import redirect_stdout
        from http.client import HTTPConnection
        from http.server import ThreadingHTTPServer
        from unittest.mock import patch
        import localapp
        from run import Vault, configure

        ready, servers = threading.Event(), []
        class Desktop(ThreadingHTTPServer):
            def serve_forever(self):
                servers.append(self)
                ready.set()
                super().serve_forever(0.03)

        with tempfile.TemporaryDirectory() as folder, patch.object(localapp, "ThreadingHTTPServer", Desktop), \
                patch.object(sys, "argv", ["run.py", "--data", folder, "--demo"]), redirect_stdout(io.StringIO()) as log:
            thread = threading.Thread(target=localapp.serve, args=(Vault, "riz-vault", configure))
            thread.start()
            self.assertTrue(ready.wait(8))
            try:
                keys = {v.split(":")[0]: v.split("#session=")[1] for v in log.getvalue().splitlines()}
                def request(path, role, status, body=None):
                    client = HTTPConnection("127.0.0.1", servers[0].server_port, timeout=5)
                    try:
                        client.request("GET" if body is None else "POST", path,
                                       None if body is None else json.dumps(body),
                                       {"Content-Type": "application/json", "X-Session": keys[role]})
                        result = client.getresponse()
                        self.assertEqual(result.status, status)
                        return result.read()
                    finally:
                        client.close()
                self.assertIn(b"Vault", request("/", "owner", 200))
                request("/vault.sqlite", "reader", 404)
                doc = json.loads(request("/api/state", "owner", 200, {}))["docs"][0]
                for op in ("delete", "revoke", "share", "original"):
                    request("/api/" + op, "reader", 403, {"id":doc["id"]})
                request("/api/redeem", "reader", 400, {"code":"expired"})
                request("/api/state", "reader", 400, [])
                request("/api/edit", "owner", 200, {"id":doc["id"], "category":"Other", "name":"Reviewed"})
                request("/api/delete", "owner", 200, {"id":doc["id"], "confirm":"Reviewed"})
            finally:
                servers[0].shutdown()
                thread.join(5)

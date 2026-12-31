import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import io
import json
from pathlib import Path
import ssl
import tempfile
import threading
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("check_site", Path(__file__).with_name("check-site.py"))
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.seen.append(self.path)
        if self.path in self.server.delayed:
            threading.Event().wait(0.2)
        status, body = self.server.responses[self.path]
        self.send_response(status)
        self.end_headers()
        try:
            self.wfile.write(body.encode())
        except BrokenPipeError:
            pass

    def log_message(self, *_):
        pass


class CheckSiteTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.server.responses = {
            "/zh": (200, '<html><div id="root"></div></html>'),
            "/": (200, '<html><div id="app"></div></html>'),
            "/api/proxy/web/articles?pageSize=1": (200, '{"code":0,"data":{"list":[{"id":1}]}}'),
        }
        self.server.seen = []
        self.server.delayed = set()
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.addCleanup(self.cleanup_server)

    def cleanup_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def report(self, timeout=1):
        return checker.check_sites(self.url, self.url, timeout, allow_http=True)

    def test_both_applications_and_real_json_are_required(self):
        self.assertTrue(self.report()["ok"])
        self.assertEqual(set(self.server.responses), set(self.server.seen))

    def test_maintenance_http_200_fails(self):
        self.server.responses["/zh"] = (200, '<html><div id="root">演示站正在重建</div></html>')
        self.assertFalse(self.report()["ok"])

    def test_http_503_and_missing_app_shell_fail(self):
        self.server.responses["/zh"] = (503, "Maintenance")
        self.server.responses["/"] = (200, "<html>nginx default</html>")
        report = self.report()
        self.assertEqual(503, report["checks"][0]["status"])
        self.assertFalse(report["checks"][1]["ok"])

    def test_invalid_or_empty_api_data_fails(self):
        for body in ('{"code":0,"data":{"list":[]}}', '{"code":503}', "<html>Maintenance</html>"):
            with self.subTest(body=body):
                self.server.responses["/api/proxy/web/articles?pageSize=1"] = (200, body)
                self.assertFalse(self.report()["ok"])

    def test_timeout_and_invalid_tls_fail(self):
        self.server.delayed.add("/zh")
        self.assertFalse(self.report(0.01)["ok"])
        with patch.object(checker, "urlopen", side_effect=ssl.SSLError("certificate verification failed")):
            self.assertFalse(checker.check_sites("https://demo.invalid", "https://admin.invalid")["ok"])

    def test_https_is_required_by_default(self):
        with self.assertRaises(ValueError):
            checker.check_sites(self.url, self.url)

    def test_failed_cli_still_writes_report_and_returns_nonzero(self):
        self.server.responses["/"] = (503, "Maintenance")
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            output = Path(folder) / "report.json"
            with patch.object(checker, "REPORT_PATH", output):
                result = checker.main(["--web-url", self.url, "--admin-url", self.url,
                                       "--allow-http", "--output", "state/site-probe.json"])
            self.assertEqual(1, result)
            self.assertFalse(json.loads(output.read_text())["ok"])

    def test_cli_rejects_arbitrary_output_paths(self):
        for output in ("../../victim.txt", "/tmp/victim.txt", "state/other.json"):
            with self.subTest(output=output), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    checker.main(["--output", output])


if __name__ == "__main__":
    unittest.main()

"""Configured lab passwords must not leak through JSON escape sequences in HAR."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
import httpx
import pytest
from tests.acceptance_helpers import ROOT  # noqa: F401: expose tools package


@pytest.mark.parametrize("value", [
    '<SYNTHETIC_PREFIX>"<SYNTHETIC_SUFFIX>',
    '<SYNTHETIC_PREFIX>\\"<SYNTHETIC_SUFFIX>',
    '<SYNTHETIC_PREFIX>\n"<SYNTHETIC_SUFFIX>',
], ids=["escaped-quote", "backslash-and-quote", "newline-and-quote"])
def test_capture_masks_entire_escaped_password_without_changing_wire_body(tmp_path, value):
    from tools.capture_http import Recorder, proxy, free_port
    received = []
    reply = b'{"ok": true}'

    class Upstream(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

        def log_message(self, *args):
            pass

    upstream = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    path = tmp_path / "synthetic.har"
    recorder = Recorder(path)
    port = free_port()
    server = proxy(port, "http://127.0.0.1:" + str(upstream.server_port), "client-bank", recorder)
    payload = {"username": "alice", "password": value}
    try:
        result = httpx.post("http://127.0.0.1:" + str(port) + "/api/auth/login",
                            json=payload, trust_env=False)
    finally:
        server.shutdown(); server.server_close()
        upstream.shutdown(); upstream.server_close()
    assert result.content == reply
    assert received == [payload]
    saved = path.read_text(encoding="utf-8")
    assert "SYNTHETIC_SUFFIX" not in saved
    entry = json.loads(saved)["log"]["entries"][0]
    assert json.loads(entry["request"]["postData"]["text"]) == {
        "username": "alice", "password": "[REDACTED]"}

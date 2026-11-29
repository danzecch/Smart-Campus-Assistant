"""The Velxio tab (https://velxio.dev) may call the local kiosk; no other website may."""
import os
import sys
import threading
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import kiosk_server as K  # noqa: E402


def start(tmp_path):
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def req(url, method, origin, extra=None):
    r = urllib.request.Request(url, method=method, headers=dict({"Origin": origin}, **(extra or {})))
    return urllib.request.urlopen(r)


def test_preflight_allows_velxio_and_private_network(tmp_path):
    srv, base = start(tmp_path)
    r = req(base + "/api/found", "OPTIONS", "https://velxio.dev",
            {"Access-Control-Request-Method": "POST", "Access-Control-Request-Private-Network": "true"})
    h = r.headers
    srv.shutdown()
    assert r.status == 204
    assert h["Access-Control-Allow-Origin"] == "https://velxio.dev"
    assert h["Access-Control-Allow-Private-Network"] == "true"
    assert "POST" in h["Access-Control-Allow-Methods"] and "Content-Type" in h["Access-Control-Allow-Headers"]


def test_answers_carry_the_header_only_for_velxio(tmp_path):
    srv, base = start(tmp_path)
    ok = req(base + "/api/items", "GET", "https://velxio.dev")
    other = req(base + "/api/items", "GET", "https://evil.example")
    srv.shutdown()
    assert ok.headers["Access-Control-Allow-Origin"] == "https://velxio.dev"
    assert other.headers["Access-Control-Allow-Origin"] is None

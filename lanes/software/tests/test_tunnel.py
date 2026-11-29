"""Free public link through a Cloudflare quick tunnel: URL parsing and the /api/info answer."""
import json
import threading
import urllib.request

import kiosk_server as K


def test_parse_tunnel_url_from_cloudflared_output():
    line = "2026-11-28T01:10:00Z INF |  https://quiet-river-1234.trycloudflare.com                          |"
    assert K.parse_tunnel_url(line) == "https://quiet-river-1234.trycloudflare.com"
    assert K.parse_tunnel_url("INF Requesting new quick Tunnel on trycloudflare.com...") is None
    assert K.parse_tunnel_url("https://api.trycloudflare.com/tunnel") is None      # the API host is not the tunnel


def test_info_reports_the_tunnel_url(tmp_path, monkeypatch):
    monkeypatch.setitem(K.TUNNEL, "url", "https://abc-def.trycloudflare.com")
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    d = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/info").read())
    srv.shutdown()
    assert d["tunnel_url"] == "https://abc-def.trycloudflare.com"


def test_no_binary_means_no_tunnel(tmp_path):
    assert K.start_tunnel(8080, str(tmp_path / "missing")) is None


def test_a_dead_tunnel_is_started_again(tmp_path, monkeypatch):
    import time
    fake = tmp_path / "cloudflared"
    fake.write_text('#!/bin/sh\necho "$$ https://fake-one-two.trycloudflare.com" >&2\necho x >> "$0.runs"\n'
                    '[ "$(wc -l < "$0.runs")" -ge 2 ] && exec sleep 30\nsleep 1\n')
    fake.chmod(0o755)
    monkeypatch.setitem(K.TUNNEL, "url", None)
    K.start_tunnel(8080, str(fake), restart_s=0.2)
    time.sleep(3.5)
    runs = len((tmp_path / "cloudflared.runs").read_text().split())
    assert runs >= 2 and K.TUNNEL["url"] == "https://fake-one-two.trycloudflare.com"


def test_fixed_tunnel_with_token_uses_the_fixed_address(tmp_path, monkeypatch):
    """Named tunnel (Olivotics domain): token file + public_url file next to the binary. Token goes by environment, not argv."""
    import time
    d = tmp_path / ".tools"
    d.mkdir()
    fake = d / "cloudflared"
    fake.write_text('#!/bin/sh\necho "$*" > "$0.args"\necho "$TUNNEL_TOKEN" > "$0.tok"\nexec sleep 20\n')
    fake.chmod(0o755)
    (d / "tunnel_token").write_text("eyJ-test-token\n")
    (d / "public_url").write_text("https://lost.example.org\n")
    monkeypatch.setitem(K.TUNNEL, "url", None)
    p = K.start_tunnel(8080, str(fake), restart_s=0.2)
    time.sleep(1.0)
    args = (d / "cloudflared.args").read_text()
    assert "tunnel" in args and "run" in args and "eyJ-test-token" not in args and "--url" not in args
    assert (d / "cloudflared.tok").read_text().strip() == "eyJ-test-token"
    assert K.TUNNEL["url"] == "https://lost.example.org"
    p.terminate()


def test_info_tells_whether_this_computer_can_resolve_the_public_address(tmp_path, monkeypatch):
    import socket
    monkeypatch.setitem(K.TUNNEL, "url", "https://lost.example.org")
    srv = K.make_server(str(tmp_path), port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    monkeypatch.setattr(socket, "gethostbyname", lambda h: "104.21.0.1")
    assert json.loads(urllib.request.urlopen(base + "/api/info").read())["tunnel_dns"] == "104.21.0.1"
    def boom(h):
        raise socket.gaierror("nope")
    monkeypatch.setattr(socket, "gethostbyname", boom)
    assert json.loads(urllib.request.urlopen(base + "/api/info").read())["tunnel_dns"] is None
    srv.shutdown()

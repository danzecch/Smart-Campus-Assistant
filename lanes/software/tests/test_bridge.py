"""velxio_bridge.js parses the serial lines of the sketch (needs node)."""
import json
import os
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
JS = os.path.join(os.path.dirname(HERE), "board", "velxio_bridge.js")


@pytest.mark.skipif(not shutil.which("node"), reason="node missing")
def test_bridge_scan_finds_room_and_photo_lines_and_ignores_source_code():
    b64 = "A" * 300
    text = ('some log\n@@ROOM 3 {"room_id":"K1.07","state":"empty"}\n@@PHOTO 1 ' + b64 +
            '\nSerial.print("@@PHOTO "); Serial.print(++photoSeq);\n')
    prog = ("global.window={};global.document={body:{textContent:''}};global.fetch=()=>0;global.setInterval=()=>0;"
            "global.clearInterval=()=>0;eval(require('fs').readFileSync(process.argv[1],'utf8'));"
            "console.log(JSON.stringify(window.__bridge.scan(process.argv[2])))")
    out = json.loads(subprocess.check_output(["node", "-e", prog, JS, text]))
    assert [(e["k"], e["n"]) for e in out] == [("ROOM", "3"), ("PHOTO", "1")]
    assert json.loads(out[0]["v"])["state"] == "empty"

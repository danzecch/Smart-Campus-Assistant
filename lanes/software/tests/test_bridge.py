"""velxio_bridge.js parses the serial lines of the sketch (needs node)."""
import json
import os
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
JS = os.path.join(os.path.dirname(HERE), "board", "velxio_bridge.js")


@pytest.mark.skipif(not shutil.which("node"), reason="node missing")
def test_bridge_scan_joins_chunks_and_waits_for_photo_taken():
    text = ('some log\n@@AFTER 4 1/2 AAAA\n@@AFTER 4 2/2 BBBB\n'
            'Serial.print("@@AFTER 9 1/1 ZZZZ");\n')
    prog = ("global.window={};global.document={body:{textContent:''}};global.fetch=()=>0;global.setInterval=()=>0;"
            "global.clearInterval=()=>0;eval(require('fs').readFileSync(process.argv[1],'utf8'));"
            "console.log(JSON.stringify(window.__bridge.scan(process.argv[2])))")
    run = lambda t: json.loads(subprocess.check_output(["node", "-e", prog, JS, t]))
    assert run(text) == []                                   # no "photo taken" yet: not complete
    out = run(text.replace("Serial.print", "AFTER photo taken, jpeg bytes=8\nSerial.print"))
    assert [(e["k"], e["n"], e["v"]) for e in out] == [("AFTER", "4", "AAAABBBB")]

"""visual_sim/index.html: the wave physics (rays bounce off walls and people) is plain JS between <core> markers; tested with node."""
import json
import os
import re
import shutil
import subprocess

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
HTML = os.path.join(os.path.dirname(HERE), "visual_sim", "index.html")
pytestmark = pytest.mark.skipif(not shutil.which("node"), reason="node missing")


def run(js: str):
    src = open(HTML, encoding="utf-8").read()
    core = re.search(r"//<core>(.*?)//</core>", src, re.S).group(1)
    out = subprocess.check_output(["node", "-e", core + "\n" + js], text=True)
    return json.loads(out)


def test_ray_bounces_inside_the_room_and_keeps_its_length():
    r = run("const s=traceRay(2,1,0.6,0.8,10,8,[],40,6); console.log(JSON.stringify({n:s.length,len:s[s.length-1].s1,"
            "inside:s.every(g=>g.x1>=-1e-6&&g.x1<=10+1e-6&&g.z1>=-1e-6&&g.z1<=8+1e-6)}))")
    assert r["n"] >= 3 and abs(r["len"] - 40) < 1e-6 and r["inside"]


def test_a_person_changes_the_path_and_marks_the_ray_as_touched():
    r = run("const a=traceRay(2,1,0,1,10,8,[],30,6); const b=traceRay(2,1,0,1,10,8,[{x:2,z:4,r:0.3}],30,6);"
            "console.log(JSON.stringify({freeTouched:a.some(g=>g.touched), touched:b.some(g=>g.touched), firstEnd:b[0].z1}))")
    assert r["freeTouched"] is False and r["touched"] is True and r["firstEnd"] < 4


def test_disturbance_is_zero_in_an_empty_room_and_grows_with_people():
    r = run("const e=disturbance([],10,8,2.8,0.3); const p1=disturbance([{x:5,z:4,r:0.28}],10,8,2.8,0.3);"
            "const p3=disturbance([{x:5,z:4,r:0.28},{x:3,z:5,r:0.28},{x:7,z:3,r:0.28}],10,8,2.8,0.3);"
            "console.log(JSON.stringify({e,p1,p3}))")
    assert r["e"] == 0 and 0 < r["p1"] < r["p3"] <= 1


def test_page_has_controls_for_people_and_is_self_contained():
    src = open(HTML, encoding="utf-8").read()
    for k in ('id="add"', 'id="remove"', 'id="clear"', "<canvas", "requestAnimationFrame"):
        assert k in src
    assert "<script src=" not in src and "http://" not in src.replace("http://www.w3.org", "")   # no library, no network

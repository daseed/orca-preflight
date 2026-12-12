"""Aperçu de la page hors Orca (non livré) : rejoue des messages produits par le vrai Controller sur le faux orca.

Usage : uv run --python 3.12 --with-requirements requirements-dev.txt python scripts/page_preview.py OUT.html [rules|form] [dark] [lang=xx]
"""
import json
import os
import sys
import tempfile
from collections.abc import Callable

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "tests", "fake_orca"), os.path.join(ROOT, "tests"), os.path.join(ROOT, "src")]

import orca
from conftest import load_fixture
from meshes import fake_object, mushroom

from orca_preflight.controller import Controller
from orca_preflight.types import JSONObject
from orca_preflight.ui import render_page

out, extra = sys.argv[1], sys.argv[2:]
orca.reset(tempfile.mkdtemp())
st = orca.state
st.set_printer(load_fixture("Bambu_Lab_X1_Carbon_0_4_nozzle"))
st.set_process(load_fixture("0_20mm_Standard_BBL_X1C"))
st.set_filaments([load_fixture("Bambu_PLA_Silk_BBL_X1C"), load_fixture("Bambu_PETG_HF_BBL_X1C")])
st.selected_process().config_data["ironing_type"] = "top"
st.set_objects([fake_object("Champignon", mesh=mushroom())])
posted: list[JSONObject] = []
lang = next((a[5:] for a in extra if a.startswith("lang=")), "fr")


def run_now(fn: Callable[[], None]) -> None:
    fn()


c = Controller(orca, posted.append, run_now, lang)
# règles perso : une active (PLA Silk), une sur un réglage vérifié par une règle livrée (en veille)
for key, kind, bounds in (("sparse_infill_speed", "range", {"max": 100}), ("outer_wall_speed", "range", {"max": 40})):
    c.handle({"cmd": "custom_add", "key": key, "kind": kind, "groups": ["pla-silk"], "bounds": bounds,
              "severity": "advised"})
overlay = c.prefs.overlay()
overlay["custom"]["outer_wall_speed"] = {"kind": "range", "groups": ["pla-silk"], "severity": "advised",
                                         "levels": {lv: {"max": 40} for lv in ("standard", "hq", "uhq")}}
c.prefs._write("overlay.json", overlay)
c = Controller(orca, posted.append, run_now, lang)
for m in ({"cmd": "init"}, {"cmd": "analyze", "level": "uhq"}):
    c.handle(m)
c.handle({"cmd": "rules_save", "profile_id": "pla-silk", "changes": {"layer_height": {"severity": "info"}}})
c.handle({"cmd": "catalog_get"})
catalog = posted[-1]
c.handle({"cmd": "rules_get", "profile_id": "pla-silk"})
replies = {"init": [p for p in posted if p["cmd"] == "state"][-1],
           "analyze": [p for p in posted if p["cmd"] == "analysis"][-1],
           "rules_get": posted[-1], "catalog_get": catalog}
dark = "dark" in extra
theme = ("--orca-bg:#2d2d31;--orca-fg:#e8e8ea;--orca-muted:#9a9aa2;--orca-border:#4a4a50;--orca-accent:#009688;"
         "--orca-accent-fg:#fff" if dark else
         "--orca-bg:#fff;--orca-fg:#262e30;--orca-muted:#6b6b6b;--orca-border:#dbdbdb;--orca-accent:#009688;"
         "--orca-accent-fg:#fff")
stub = """<style>:root{%s}</style><script>
var R=%s, h=null, AUTO=%s, FORM=%s;
window.orca={onMessage:function(f){h=f},postMessage:function(m){var r=R[m.cmd];if(r)setTimeout(function(){h(JSON.stringify(r))},0)}};
setTimeout(function(){document.querySelector('[data-tab=check]').click();
  document.getElementById('analyze').click();
  if(AUTO)setTimeout(function(){document.getElementById('tab-rules').click();
    if(FORM)setTimeout(function(){document.getElementById('add-setting').click()},50)},50)},50);
</script>""" % (theme, json.dumps(replies), "true" if "rules" in extra or "form" in extra else "false",
                "true" if "form" in extra else "false")
html = render_page().replace("<head>", "<head>" + stub, 1)
open(out, "w", encoding="utf-8").write(html)
print(out)

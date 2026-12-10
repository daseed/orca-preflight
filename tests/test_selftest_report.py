from __future__ import annotations

from orca_preflight.selftest.report import exit_code, render
from orca_preflight.selftest.verdict import Outcome, Status


def _o(cid: str, s: Status, msg: str = "") -> Outcome:
    return Outcome(cid, "7_bloc_coques", s, [msg] if msg else [])


def test_render_counts_and_sections():
    txt = render([_o("A1", Status.OK), _o("B5", Status.FAIL, "constat absent"), _o("D2", Status.CHECK, "plateau")],
                 ["F1 : libellés"], "Auto-test")
    assert txt.splitlines()[0] == "Auto-test — 3 cas : 1 OK, 1 ÉCHEC, 1 À VÉRIFIER (+ 1 manuel)"
    assert "## ÉCHEC" in txt and "- B5 (7_bloc_coques) : constat absent" in txt
    assert "## À VÉRIFIER" in txt and "- D2 (7_bloc_coques) : plateau" in txt
    assert "## Manuel" in txt and "- F1 : libellés" in txt
    assert txt.index("## ÉCHEC") < txt.index("## À VÉRIFIER") < txt.index("## Manuel")
    assert "A1" not in txt


def test_exit_codes():
    assert exit_code([_o("A", Status.OK)], []) == 0
    assert exit_code([_o("A", Status.OK), _o("B", Status.CHECK), _o("C", Status.FAIL)], []) == 1
    assert exit_code([_o("A", Status.CHECK)], []) == 2


def test_exit_code_manual_only_is_2():
    assert exit_code([_o("A", Status.OK)], ["F1"]) == 2

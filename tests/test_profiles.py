import copy

from orca_preflight.profiles import select_profile
from orca_preflight.rules.loader import Profile, load_ruleset
from orca_preflight.types import FilamentSlot

rs = load_ruleset()


def slot(type: str = "PLA", vendor: str = "", chain: tuple[str, ...] = ("x",)) -> FilamentSlot:

    return FilamentSlot(slot=1, name=chain[0], filament_type=type, vendor=vendor,
                        chain_names=list(chain), config={}, system_config=None)


def test_silk_by_inherited_name():
    s = slot(type="PLA", chain=("Mon Sunlu brillant", "Generic PLA Silk @base", "fdm_filament_pla"))
    assert select_profile(s, rs).id == "pla-silk"


def test_plain_pla_case_insensitive():
    assert select_profile(slot(type="pla", chain=("Bambu PLA Basic",)), rs).id == "pla"


def test_unknown_type_falls_back_to_default():
    for t in ["PLA-CF", "", "Unknown"]:
        assert select_profile(slot(type=t, chain=("x",)), rs).id == "default"


def test_petg_family_includes_pctg():
    assert select_profile(slot(type="PCTG"), rs).id == "petg"


def test_vendor_variant_beats_variant():
    rs2 = copy.deepcopy(rs)
    base = rs2.profiles["pla-silk"]
    rs2.profiles["bambu-pla-silk"] = Profile(
        id="bambu-pla-silk", label={"fr": "Bambu PLA Silk", "en": "Bambu PLA Silk"}, extends="pla-silk",
        match={"filament_type": ["PLA"], "vendor": ["Bambu Lab"], "name_contains": ["silk"]},
        rules=base.rules, chain=["bambu-pla-silk"] + base.chain, own_rule_ids=set())
    s = slot(type="PLA", vendor="bambu lab", chain=("Bambu PLA Silk @base",))
    assert select_profile(s, rs2).id == "bambu-pla-silk"
    assert select_profile(slot(type="PLA", vendor="Sunlu", chain=("Silk",)), rs2).id == "pla-silk"


def test_tie_broken_by_id():
    rs3 = copy.deepcopy(rs)
    p = rs3.profiles["pla"]
    rs3.profiles["aaa"] = Profile(id="aaa", label=p.label, extends="default", match=dict(p.match),
                                  rules=p.rules, chain=["aaa", "default"], own_rule_ids=set())
    assert select_profile(slot(type="PLA"), rs3).id == "aaa"

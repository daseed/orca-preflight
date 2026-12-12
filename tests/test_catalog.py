"""Catalogue livré des réglages proposés aux règles perso."""
from orca_preflight import catalog, labels
from orca_preflight.types import Target


def test_known_entries():
    e = catalog.entry("layer_height")
    assert e is not None and (e.target, e.page, e.group, e.type) == (Target.PROCESS, "Quality", "Layer height", "float")
    fan = catalog.entry("fan_max_speed")
    assert fan is not None and fan.target == Target.FILAMENT and fan.page == "Cooling" and fan.max == 100.0
    seam = catalog.entry("seam_position")
    assert seam is not None and seam.type == "enum" and "aligned" in seam.values
    dens = catalog.entry("sparse_infill_density")
    assert dens is not None and dens.type == "percent"


def test_excluded():
    for key in ("line_width", "filename_format", "filament_start_gcode", "support_interface_filament", "nope"):
        assert catalog.entry(key) is None, key


def test_entries_in_orca_order():
    keys = [e.key for e in catalog.entries()]
    assert keys.index("layer_height") < keys.index("seam_position") < keys.index("sparse_infill_density")


def test_labels_everywhere():
    for e in catalog.entries():
        assert labels.label(e.key, "en") != e.key, e.key
        assert catalog.page_label(e.page, "fr"), e.page
        assert catalog.group_label(e.group, "fr") or not e.group, e.group
    assert catalog.page_label("Cooling", "fr") == "Refroidissement"
    assert catalog.page_label("Cooling", "xx") == "Cooling"


def test_display_label_disambiguates():
    assert catalog.display_label("sparse_infill_speed", "fr") == "Remplissage (Vitesse › Autres couches)"
    assert catalog.display_label("seam_position", "fr") == labels.label("seam_position", "fr")   # déjà unique
    assert catalog.display_label("outer_wall_speed", "fr") == labels.label("outer_wall_speed", "fr")   # libellé écrit
    assert catalog.display_label("not_a_key", "fr") == "not_a_key"

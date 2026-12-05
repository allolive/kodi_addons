"""The lens window Kodi is told, for its Dolby Vision boost."""

from shutter3d import core


def test_what_each_emitter_tells():
    assert core.lens_told("pi", 5300) == 5300
    assert core.lens_told("pi", None) is None
    assert core.lens_told("board", 5300) is None
    assert core.lens_told("", 5300) is None


def test_the_file_is_written_and_taken_away(tmp_path):
    path = str(tmp_path / "run" / "lens")
    assert core.tell_lens(5300, path)
    with open(path) as f:
        assert f.read() == "5300\n"
    assert core.tell_lens(None, path)
    assert core.tell_lens(None, path)
    assert not (tmp_path / "run" / "lens").exists()


def test_what_is_told_about_the_lens_colour():
    assert core.tint_told("pi", 100, 91, 105) == "1.000 0.910 1.050"
    assert core.tint_told("pi", 100, 100, 100) is None
    assert core.tint_told("pi", 95, 95, 95) is None
    assert core.tint_told("board", 100, 91, 105) is None
    assert core.tint_told("", 100, 91, 105) is None


def test_the_colour_file(tmp_path):
    path = str(tmp_path / "run" / "tint")
    assert core.tell("1.000 0.910 1.050", path)
    with open(path) as f:
        assert f.read() == "1.000 0.910 1.050\n"
    assert core.tell(None, path)
    assert not (tmp_path / "run" / "tint").exists()


def test_the_tint_is_on_by_default():
    import os
    import xml.dom.minidom
    path = os.path.join(os.path.dirname(__file__), "..", "..", "addons",
                        "service.shutter3d.allolive", "resources", "settings.xml")
    values = {}
    for setting in xml.dom.minidom.parse(path).getElementsByTagName("setting"):
        default = setting.getElementsByTagName("default")
        if default:
            values[setting.getAttribute("id")] = default[0].firstChild.data
    colour = [int(values["lens_" + name]) for name in ("red", "green", "blue")]
    assert core.tint_told("pi", *colour) == "1.000 0.910 1.050"


def test_what_is_told_about_the_open_lens():
    assert core.transmission_told("pi", 40) == "0.400"
    assert core.transmission_told("pi", 100) is None
    assert core.transmission_told("pi", 0) is None
    assert core.transmission_told("board", 40) is None


def test_what_is_told_about_the_boost():
    assert core.boost_told("pi", False) == "0"
    assert core.boost_told("pi", True) is None
    assert core.boost_told("board", False) is None and core.boost_told("", False) is None


def test_kodis_boost_numbers_are_read_whole_or_not_at_all():
    dv = "film dv\nopen 24.6\nopen_us 5117\ntransmission 40\ncalculated 10.18\nboost 1\nmultiplier 10.18\npeak 2485\n"
    assert core.parse_boost_status(dv)["calculated"] == 10.18
    for text in ("", "film dv\n", dv.replace("film dv", "film hdr"), dv.replace("24.6", "x"),
                 dv.replace("film dv", "film sdr")):
        assert core.parse_boost_status(text) is None, text
    assert core.parse_boost_status(dv.replace("film dv", "film sdr") + "cap 1740\nused 10.18\n")


def test_what_is_told_about_sdr_films():
    assert core.sdr_told("pi", True) == "1"
    assert core.sdr_told("pi", False) is None
    assert core.sdr_told("board", True) is None
    assert core.sdr_told("", True) is None

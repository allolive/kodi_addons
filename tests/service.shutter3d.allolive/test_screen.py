"""The screen's values and words."""
import importlib.util
import os
import re
import xml.dom.minidom

from shutter3d import screen, status

ADDON = os.path.join(os.path.dirname(__file__), "..", "..", "addons", "service.shutter3d.allolive")


def read(*path):
    with open(os.path.join(ADDON, *path), encoding="utf-8") as f:
        return f.read()


def test_values_step_within_their_ranges():
    assert screen.stepped("lens_green", 91, 1) == 92
    assert screen.stepped("lens_green", 80, -1) == 80
    assert screen.stepped("lens_transmission", 100, 1) == 100
    assert screen.stepped("lens_redraw_adjust_us", -400, -1) == -500
    assert screen.stepped("start_pause", 0.2, 1) == 0.3
    assert screen.stepped("start_pause", 0.0, -1) == 0.0


def test_the_ranges_are_the_settings_ranges():
    seen = 0
    for setting in xml.dom.minidom.parseString(read("resources", "settings.xml")).getElementsByTagName("setting"):
        name = setting.getAttribute("id")
        if name in screen.RANGES:
            lo, hi, step = (float(setting.getElementsByTagName(tag)[0].firstChild.data)
                            for tag in ("minimum", "maximum", "step"))
            assert (lo, hi, step) == tuple(float(v) for v in screen.RANGES[name]), name
            seen += 1
    assert seen == len(screen.RANGES)


def test_the_first_sections_cards():
    none, idle = {}, {"board": "/dev/ttyACM0", "kind": "pi", "delay_us": 100}
    film = dict(idle, in_3d=True)
    assert screen.status_card(none)[1:4:2] == ("No emitter found", "")
    assert screen.status_card(film)[3] == ""
    assert screen.status_card(idle)[1:4:2] == ("Standby: starts with a 3D film", "Test glasses")
    for state in (none, idle, film):                 # as the header's status: colour and first word
        colour, head, _ = status.summary(state)
        card = screen.status_card(state)
        assert card[0] == colour and card[1].startswith(head.split(":")[0])
    assert screen.status_card(idle)[0] == status.GREY and screen.status_card(film)[0] == status.GREEN
    assert screen.glasses_card("pi").startswith("Bluetooth") and "µs" not in screen.glasses_card("board")
    text = screen.picture_card(True, 40, (100, 91, 105))
    assert "100 / 91 / 105" in text and "in HDR: on" in text and "closed" not in text


def test_the_emitter_card_is_only_what_is_reported():
    assert screen.emitter_card({})[0] == "Not connected"
    title, text = screen.emitter_card({"board": "/dev/ttyACM0", "kind": "board", "info": {}})
    assert title == "VESA board connected" and text == "Port: /dev/ttyACM0"
    state = {"board": "/dev/ttyACM1", "kind": "pi", "build": "abc1234",
             "info": {"version": "0.1.1", "address": "B8:27:EB:00:11:22", "broadcast": True,
                      "glasses": [["00:11:22:33:44:55", 80]]}}
    title, text = screen.emitter_card(state)
    assert title == "Raspberry Pi connected" and "0.1.1, build abc1234" in text and "battery 80 %" in text
    assert "Broadcasting" not in text and "Broadcasting" in screen.emitter_card(dict(state, in_3d=True))[1]


def test_the_boost_page_says_only_kodis_numbers():
    assert len(screen.boost_values(None, True)) == len(screen.BOOST_ROWS)
    assert set(screen.boost_values(None, True)[1:]) == {screen.LATER}
    assert set(screen.boost_values(None, False)) == {screen.NEWER}
    sdr = {"film": "sdr", "open": 24.6, "transmission": 40, "calculated": 10.18, "boost": 1,
           "multiplier": 10.18, "open_us": 5117, "peak": 2485, "cap": 1740, "used": 10.17, "white": 1017}
    assert screen.boost_values(sdr, True) == ["SDR", "24.6 %", "40 %", "×10.18", "×10.17", "2485 nits",
                                              "70 % of peak: 1740 nits", "1017 nits"]
    off = dict(sdr, film="dv", boost=0, multiplier=1)
    assert screen.boost_values(off, True)[4] == "boost off"
    for _, _, text in screen.BOOST_ROWS:
        assert screen.panel_fits(text)
    assert screen.panel_fits(screen.HOW + "\n\n" + screen.NO_SWITCH)
    assert "lower lens transmission" in screen.HOW.lower()


def test_what_the_boost_switch_greys():
    assert screen.boost_blocked(True, True) == {}
    assert list(screen.boost_blocked(True, False)) == ["sdr_as_hdr"]
    assert list(screen.boost_blocked(False, True)) == ["boost_enabled"]
    assert "Boost: off" in screen.picture_card(True, 40, (100, 91, 105), False)
    assert "Boost: on" in screen.picture_card(True, 40, (100, 91, 105), True)


def test_the_lens_open_time_is_estimated_from_the_lens_timing():
    assert screen.open_time(True, -400, 5700) == "about 5127 µs (estimated)"
    assert screen.open_time(False, -400, 5700) == "about 10427 µs (estimated)"
    help_text = screen.open_help(True, -400, 5700)
    assert "24 fps: 5117 µs" in help_text and "30 fps: 3033 µs" in help_text
    assert screen.panel_fits(help_text) and screen.panel_fits(screen.REDRAW_HELP)


def test_menu_offers_only_what_is_of_use():
    assert screen.menu_items("lens_red", 100, help_text="short") == []
    assert screen.menu_items("lens_red", 101, help_text="short") == ["reset"]
    assert screen.menu_items(help_text="short", panel=False) == ["help"]
    assert screen.menu_items(help_text="long words " * 200) == ["help"]
    assert screen.menu_items(typed=True, help_text="short") == ["type"]
    assert screen.menu_word([]) is None and screen.menu_word(["reset", "help"]) == "reset, help"


def test_the_hints_are_virtual_sounds():
    assert screen.hint("sidebar") == "Up/Down: section    OK: open it    Back: close"
    assert screen.hint("value", menu="all values") == "OK: change    Menu: all values    Back: sections"
    assert screen.hint("value", editing=True) == "Left/Right: change    OK or Back: done"
    assert screen.hint("action", verb="start", back="Glasses") == "OK: start    Back: Glasses"


def test_reset_goes_back_to_the_settings_defaults():
    seen = 0
    for setting in xml.dom.minidom.parseString(read("resources", "settings.xml")).getElementsByTagName("setting"):
        name = setting.getAttribute("id")
        if name in screen.DEFAULTS:
            assert float(setting.getElementsByTagName("default")[0].firstChild.data) == screen.DEFAULTS[name]
            seen += 1
    assert seen == len(screen.DEFAULTS)


def generator():
    spec = importlib.util.spec_from_file_location("shutter3d_skin", os.path.join(ADDON, "resources", "skin.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_windows_are_the_generators():
    for name, make in generator().WINDOWS:
        assert read("resources", "skins", "Default", "1080i", name) == make(), name


def test_the_windows_are_whole():
    media = os.path.join(ADDON, "resources", "skins", "Default", "media")
    for name, _ in generator().WINDOWS:
        window = xml.dom.minidom.parseString(read("resources", "skins", "Default", "1080i", name))
        ids = [int(c.getAttribute("id")) for c in window.getElementsByTagName("control") if c.getAttribute("id")]
        assert len(ids) == len(set(ids)), name
        # every control a move leads to is there
        for tag in ("onup", "ondown", "onleft", "onright"):
            for move in window.getElementsByTagName(tag):
                assert int(move.firstChild.data) in ids, name
        for texture in window.getElementsByTagName("texture"):
            file = texture.firstChild.data
            if not file.startswith(("$", "colors/", "buttons/")):
                assert os.path.exists(os.path.join(media, file)), file
            if texture.getAttribute("fallback"):
                assert os.path.exists(os.path.join(media, texture.getAttribute("fallback")))
    assert os.path.exists(os.path.join(media, "msg-warn.png"))


def test_every_string_the_screen_and_settings_name_is_there():
    strings = set(re.findall(r'msgctxt "#(\d+)"', read("resources", "language", "resource.language.en_gb",
                                                       "strings.po")))
    named = set(re.findall(r'(?:label|help)="(30\d{3})"', read("resources", "settings.xml")))
    named |= set(re.findall(r"\b(30\d{3})\b", read("default.py")))
    assert named <= strings, named - strings

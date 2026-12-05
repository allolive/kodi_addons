"""The screen driven with Kodi's modules stubbed: rows changed as Virtual Sound's are."""
import importlib.util
import os
import sys
import types
import xml.dom.minidom

ADDON = os.path.join(os.path.dirname(__file__), "..", "..", "addons", "service.shutter3d.allolive")
LEFT, RIGHT, UP, DOWN, SELECT, BACK, MENU = 1, 2, 3, 4, 7, 92, 117


class Addon:
    values = {}

    def __init__(self, *args):
        pass

    def getAddonInfo(self, key):
        return {"name": "Active 3D", "version": "0", "path": ADDON}.get(key, "service.shutter3d.allolive")

    def getLocalizedString(self, number):
        return "s%d" % number

    def getSettingInt(self, key):
        return int(self.values.get(key, 0))

    getSettingNumber = getSettingInt

    def getSettingBool(self, key):
        return bool(self.values.get(key, True))

    def setSettingInt(self, key, value):
        self.values[key] = value

    setSettingNumber = setSettingBool = setSettingInt


class Control:
    def __init__(self):
        self.label = self.label2 = self.text = ""
        self.visible, self.enabled, self.items, self.at = True, True, [], 0

    def setLabel(self, label, label2=""):
        self.label, self.label2 = label, label2

    def setText(self, text):
        self.text = text

    def setVisible(self, on):
        self.visible = on

    def setEnabled(self, on):
        self.enabled = on

    def reset(self):
        self.items, self.at = [], 0

    def addItem(self, item):
        self.items.append(item)

    def selectItem(self, at):
        self.at = at

    def getSelectedPosition(self):
        return self.at


class Dialog:
    def __init__(self, *args, **kwargs):
        pass

    def getControl(self, number):
        return self.__dict__.setdefault("controls", {}).setdefault(number, Control())

    def setProperty(self, name, value):
        self.__dict__.setdefault("props", {})[name] = value

    def setFocusId(self, number):
        self.focus = number

    def getFocusId(self):
        return self.__dict__.get("focus", 0)

    def close(self):
        pass


class ListItem:
    def __init__(self, *args):
        pass

    def setArt(self, art):
        pass


def screen(monkeypatch):
    told = []
    xbmc = types.SimpleNamespace(
        Monitor=lambda: types.SimpleNamespace(waitForAbort=lambda s: True, abortRequested=lambda: False),
        Player=object, executebuiltin=told.append, executeJSONRPC=lambda s: "{}", log=lambda *a: None,
        getCondVisibility=lambda s: True, LOGERROR=3)
    gui = types.SimpleNamespace(
        WindowXMLDialog=Dialog, ListItem=ListItem,
        Window=lambda n: types.SimpleNamespace(getProperty=lambda name: '{"kind": "pi", "board": "/dev/ttyACM0", "delay": 100, '
                                              '"delays": {"23.976": 100, "25": 300}}'),
        ACTION_MOVE_LEFT=LEFT, ACTION_MOVE_RIGHT=RIGHT, ACTION_MOVE_UP=UP, ACTION_MOVE_DOWN=DOWN,
        ACTION_SELECT_ITEM=SELECT, ACTION_NAV_BACK=BACK, ACTION_PARENT_DIR=9, ACTION_PREVIOUS_MENU=10,
        ACTION_STOP=13)
    for name, module in (("xbmc", xbmc), ("xbmcgui", gui), ("xbmcaddon", types.SimpleNamespace(Addon=Addon)),
                         ("xbmcvfs", types.SimpleNamespace(translatePath=lambda path: "/nonexistent"))):
        monkeypatch.setitem(sys.modules, name, module)
    import shutter3d
    for name in ("ids", "dialogs"):
        monkeypatch.delitem(sys.modules, "shutter3d." + name, raising=False)
        monkeypatch.delattr(shutter3d, name, raising=False)
    spec = importlib.util.spec_from_file_location("shutter3d_default", os.path.join(ADDON, "default.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    Addon.values = {"lens_transmission": 40}
    for name in ("BOOST_TAKEN_FILE", "BOOST_STATUS_FILE"):
        monkeypatch.setattr(module.core, name, "/nonexistent")
    return module, told


def key(window, action):
    window.onAction(types.SimpleNamespace(getId=lambda: action))


def test_a_value_row_is_changed_after_ok(monkeypatch):
    module, told = screen(monkeypatch)
    window = module.Main(page="picture")
    window.onInit()
    row = window.getControl(310)
    window.setFocusId(310)
    key(window, RIGHT)
    assert Addon.values["lens_transmission"] == 40 and row.label2 == "40 %"
    window.onClick(310)
    assert row.label2 == "‹ 40 % ›"
    assert window.getControl(95).label == "Left/Right: change    OK or Back: done"
    key(window, RIGHT)
    assert Addon.values["lens_transmission"] == 41
    window.setFocusId(311)
    window.setFocusId(311)
    window.onFocus(311)                              # Down: edit mode goes along
    assert window.getFocusId() == 311 and window.editing == 311
    assert row.label2 == "41 %" and window.getControl(311).label2.startswith("\u2039 ")
    key(window, RIGHT)
    assert window.getControl(311).label2.startswith("\u2039 ") and Addon.values["lens_transmission"] == 41
    key(window, BACK)
    assert window.editing is None and window.getFocusId() == 311
    assert not window.getControl(311).label2.startswith("\u2039 ")
    key(window, LEFT)
    assert window.getFocusId() == 9000
    assert window.getControl(95).label.startswith("Up/Down: section")


def test_edit_mode_stays_on_over_a_read_only_row(monkeypatch):
    module, told = screen(monkeypatch)
    window = module.Main(page="timing")
    window.onInit()

    def move(control):
        window.setFocusId(control)
        window.onFocus(control)

    move(403)
    window.onClick(403)
    assert window.getControl(403).label2.startswith("\u2039 ")
    for fact in (406, 402):                          # read only: nothing to change, the mode stays
        move(fact)
        values = dict(Addon.values)
        key(window, LEFT)
        key(window, RIGHT)
        assert window.editing == fact and window.getFocusId() == fact and Addon.values == values
        assert "\u2039" not in window.getControl(fact).label2
        assert window.getControl(95).label == "Cannot be changed    Back: done"
    move(401)
    assert window.getControl(401).label2.startswith("\u2039 ")
    assert window.getControl(95).label == "Left/Right: change    OK or Back: done"
    move(402)
    window.onClick(402)                              # OK there ends it
    assert window.editing is None
    move(403)
    assert not window.getControl(403).label2.startswith("\u2039 ")


def test_each_rates_delay_is_on_the_crosstalk_page(monkeypatch):
    module, told = screen(monkeypatch)
    window = module.Main(page="delay")
    window.onInit()
    assert window.getFocusId() == 600
    assert window.getControl(600).label2 == "100 µs" and window.getControl(602).label2 == "300 µs"
    window.onClick(600)
    key(window, RIGHT)
    assert any("delay_23p976_200" in line for line in told)
    assert window.getControl(600).label2 == "‹ 200 µs ›"
    key(window, BACK)
    key(window, BACK)
    assert window.props["page"] == "crosstalk" and window.getFocusId() == 410
    window.goto("crosstalk", 405)
    window.onFocus(405)
    assert window.getControl(95).label.startswith("OK: choose a frame rate")
    window.onClick(405)
    assert window.next == "pattern" and not window.open


def test_every_row_a_page_names_is_in_its_group(monkeypatch):
    module, _ = screen(monkeypatch)
    with open(os.path.join(ADDON, "resources", "skins", "Default", "1080i", "script-shutter3d-main.xml"),
              encoding="utf-8") as f:
        window = xml.dom.minidom.parseString(f.read())
    ids = {int(c.getAttribute("id")) for c in window.getElementsByTagName("control") if c.getAttribute("id")}
    main = module.Main
    for rows in main.PAGES.values():
        assert set(rows) <= ids
    named = {v for k, v in vars(main).items() if k.isupper() and type(v) is int}
    assert named <= ids, named - ids


def test_crosstalk_opens_its_two_pages(monkeypatch):
    module, _ = screen(monkeypatch)
    window = module.Main(page="crosstalk")
    window.onInit()
    for row, page, first, title in ((410, "delay", 600, "3D glasses delay"), (411, "timing", 401, "Lens timing")):
        window.setFocusId(row)
        window.onFocus(row)
        assert window.getControl(95).label.startswith("OK: open the page")
        window.onClick(row)
        assert window.props["page"] == page and window.getFocusId() == first
        assert window.getControl(97).label == title
        assert window.getControl(9000).getSelectedPosition() == 2
        key(window, BACK)
        assert window.props["page"] == "crosstalk" and window.getFocusId() == row
        assert window.getControl(97).label == ""


def test_every_row_has_an_id_and_no_row_is_cut():
    """A grouplist links Up and Down by id: a row without one stops them there."""
    path = os.path.join(ADDON, "resources", "skins", "Default", "1080i", "script-shutter3d-main.xml")
    with open(path, encoding="utf-8") as f:
        window = xml.dom.minidom.parseString(f.read())

    def number(control, tag):
        return int(control.getElementsByTagName(tag)[0].firstChild.data)

    lists = [c for c in window.getElementsByTagName("control")
             if c.getAttribute("type") == "grouplist" and c.getAttribute("id") != "9000"]
    assert lists
    seen = []
    for rows in lists:
        children = [c for c in rows.childNodes if getattr(c, "tagName", "") == "control"]
        assert all(c.getAttribute("id") for c in children)
        seen += [c.getAttribute("id") for c in children]
        gap = number(rows, "itemgap")
        pitches = {number(c, "height") + gap for c in children}
        assert len(pitches) == 1 and (number(rows, "height") + gap) % pitches.pop() == 0
    assert len(seen) == len(set(seen))


def test_a_vesa_board_has_no_picture_section(monkeypatch):
    module, _ = screen(monkeypatch)
    window = module.Main(page="picture")
    window.onInit()
    assert len(window.getControl(9000).items) == 5
    monkeypatch.setattr(module, "read_state", lambda: {"kind": "board", "board": "/dev/ttyACM0"})
    window.refresh()
    assert window.props["page"] == "home" and len(window.getControl(9000).items) == 4
    assert not window.getControl(131).visible and window.getFocusId() == 100
    window.goto("settings")
    assert window.getControl(9000).getSelectedPosition() == 3


def test_menu_on_a_row(monkeypatch):
    module, _ = screen(monkeypatch)
    shown, menus = [], []
    monkeypatch.setattr(module.dialogs, "show", lambda *args: shown.append(args))
    module.xbmcgui.Dialog = lambda: types.SimpleNamespace(contextmenu=lambda items: menus.append(items) or -1)
    window = module.Main()
    window.onInit()
    window.setFocusId(130)
    key(window, MENU)                                # one item, the help: at once
    assert len(shown) == 1 and not menus
    window.goto("picture")
    window.setFocusId(310)
    window.onFocus(310)
    key(window, MENU)                                # at its default, the help beside it: nothing
    assert len(shown) == 1 and not menus
    assert "Menu" not in window.getControl(95).label
    Addon.values["lens_transmission"] = 55
    window.refresh()
    key(window, MENU)
    assert menus == [["Reset to default (40 %)"]]


def test_the_window_closes_when_the_add_on_is_updated(monkeypatch):
    module, _ = screen(monkeypatch)
    versions = iter(["1", "2"])
    waits = iter([False, True])
    notes = []
    module.xbmc.Monitor = lambda: types.SimpleNamespace(waitForAbort=lambda s: next(waits))
    module.xbmcgui.Dialog = lambda: types.SimpleNamespace(notification=lambda *args: notes.append(args))
    monkeypatch.setattr(module, "installed_version", lambda: next(versions))
    window = module.Main()
    window.open = True
    window.follow()
    assert not window.open and len(notes) == 1


def test_the_status_card_starts_the_tuning(monkeypatch):
    module, told = screen(monkeypatch)
    window = module.Main()
    window.onInit()
    assert window.getControl(104).label.startswith("Test glasses")
    window.onClick(100)
    assert window.next == "pattern" and not window.open


def test_a_vesa_board_has_no_lens_timing(monkeypatch):
    module, _ = screen(monkeypatch)
    window = module.Main(page="timing")
    window.onInit()
    assert window.getControl(406).label2.endswith("(estimated)[/COLOR]")
    monkeypatch.setattr(module, "read_state", lambda: {"kind": "board", "board": "/dev/ttyACM0"})
    window.refresh()
    assert window.getControl(404).visible and not window.getControl(401).visible


def test_greyed_rows_take_focus_for_their_help(monkeypatch):
    module, told = screen(monkeypatch)
    shown = []
    monkeypatch.setattr(module.dialogs, "show", lambda *args: shown.append(args))
    window = module.Main(page="settings")
    window.onInit()
    assert window.getFocusId() == 500                # opening still lands on a row to change
    for page, row in (("timing", 402), ("glasses", 200), ("settings", 501), ("settings", 502)):
        window.goto(page, row)
        assert window.getFocusId() == row
        window.onFocus(row)
        assert window.getControl(row).label.startswith("[COLOR grey]")
        assert "annot be changed" in window.getControl(96).text or "ead only" in window.getControl(96).text
        assert window.getControl(95).label.startswith("Cannot be changed")
        values, said = dict(Addon.values), len(told)
        window.onClick(row)
        key(window, RIGHT)
        key(window, MENU)
        assert window.editing is None and window.next is None and window.getFocusId() == row
        assert Addon.values == values and len(told) == said and not shown
        key(window, LEFT)
        assert window.getFocusId() == 9000


def test_the_status_card_says_why_it_cannot_test(monkeypatch):
    module, told = screen(monkeypatch)
    shown = []
    monkeypatch.setattr(module.dialogs, "show", lambda *args: shown.append(args))
    monkeypatch.setattr(module, "read_state", lambda: {"kind": "pi", "board": "/dev/ttyACM0", "in_3d": True})
    window = module.Main()
    window.onInit()
    assert window.getFocusId() == 100 and window.getControl(104).label == ""
    assert window.getControl(95).label.startswith("Cannot be changed")
    window.onClick(100)
    assert window.next is None
    key(window, MENU)
    assert "Stop the 3D film first" in shown[0][1]
    monkeypatch.setattr(module, "read_state", lambda: {})
    window.refresh()
    assert "No emitter found" in window.help_of(100)


def test_the_tuning_panel_s_vesa_row_takes_focus(monkeypatch):
    module, told = screen(monkeypatch)
    monkeypatch.setattr(module, "read_state", lambda: {"kind": "board", "board": "/dev/ttyACM0", "delay": 100})
    window = module.Tune(rate="24")
    window.setFocusId(45)
    window.refresh()
    assert window.getControl(45).enabled and window.getControl(45).label.startswith("[COLOR grey]")
    assert "VESA" in window.getControl(60).text and window.getControl(95).label.startswith("Cannot be changed")
    said = len(told)
    window.onClick(45)
    key(window, RIGHT)
    assert len(told) == said


def test_without_the_switch_the_boost_row_says_so(monkeypatch):
    module, _ = screen(monkeypatch)
    window = module.Main(page="picture")
    window.onInit()
    assert window.getFocusId() == 300                # SDR as HDR works as before
    window.goto("picture", 320)
    window.onClick(320)
    assert window.editing is None and "newer system" in window.getControl(96).text
    assert window.getControl(320).label.startswith("[COLOR grey]")


def test_with_the_boost_off_sdr_as_hdr_is_greyed_and_the_numbers_show(monkeypatch, tmp_path):
    module, _ = screen(monkeypatch)
    taken, status = tmp_path / "kodi_boost", tmp_path / "boost_status"
    taken.write_text("1\n")
    monkeypatch.setattr(module.core, "BOOST_TAKEN_FILE", str(taken))
    monkeypatch.setattr(module.core, "BOOST_STATUS_FILE", str(status))
    Addon.values["boost_enabled"] = False
    window = module.Main(page="picture")
    window.onInit()
    assert window.getFocusId() == 320
    window.setFocusId(300)
    window.onFocus(300)
    values = dict(Addon.values)
    window.onClick(300)
    key(window, RIGHT)
    key(window, MENU)
    assert Addon.values == values and window.editing is None
    assert "Turn on Boost brightness" in window.getControl(96).text
    assert window.getControl(95).label.startswith("Cannot be changed")
    window.onClick(322)
    assert window.props["page"] == "boost" and window.getControl(701).label2.endswith("after a 3D film[/COLOR]")
    status.write_text("film dv\nopen 24.6\nopen_us 5117\ntransmission 40\ncalculated 10.18\nboost 0\n"
                      "multiplier 1.00\npeak 2485\n")
    window.refresh()
    assert "24.6 %" in window.getControl(701).label2 and "boost off" in window.getControl(704).label2
    key(window, BACK)
    assert window.props["page"] == "picture" and window.getFocusId() == 322
    window.setFocusId(320)
    window.onClick(320)
    key(window, RIGHT)
    assert Addon.values["boost_enabled"] is True
    assert not window.getControl(300).label.startswith("[COLOR grey]")

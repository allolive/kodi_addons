"""The service's delay per frame rate and depths per film, with Kodi's modules stubbed."""
import importlib
import json
import os
import sys
import types


class Addon:
    def __init__(self, *args):
        pass

    def getAddonInfo(self, key):
        return "service.shutter3d.allolive"

    def getSettingNumber(self, key):
        return 0.0

    def getSettingInt(self, key):
        return 0

    def getSettingBool(self, key):
        return True


class Kodi:
    """What the service sees of Kodi: the film rate, the playing item, its settings."""

    def __init__(self, tmp_path):
        self.fps = "0"
        self.file = None                          # the playing video item
        self.settings = {"subtitles.stereoscopicdepthoffset": 0}
        self.dir = tmp_path
        self.paths = {}

    def rpc(self, method, **params):
        if method == "Settings.SetSettingValue":
            if params["setting"] not in self.settings:
                return None
            self.settings[params["setting"]] = params["value"]
            return True
        if method == "Player.GetActivePlayers":
            return [{"type": "video", "playerid": 1}] if self.file else []
        if method == "Player.GetProperties":
            return {"speed": 1}
        if method == "Player.GetItem":
            return {"item": {"file": self.file}}
        raise AssertionError(method)

    def path(self, path):
        """special:// paths in this test's directory."""
        return self.paths.get(path) or str(self.dir / path.replace("special://", "").replace("/", "_"))


class Window:
    props = {}

    def __init__(self, id):
        pass

    def setProperty(self, name, value):
        self.props[name] = value

    def clearProperty(self, name):
        self.props.pop(name, None)


def service(monkeypatch, tmp_path, guisettings=None, kodi_films=None, start=True):
    stubs = {
        "xbmc": types.SimpleNamespace(LOGINFO=1, LOGWARNING=2, log=lambda *a: None,
                                      Monitor=object, getInfoLabel=None),
        "xbmcaddon": types.SimpleNamespace(Addon=Addon),
        "xbmcgui": types.SimpleNamespace(Window=Window),
        "xbmcvfs": types.SimpleNamespace(translatePath=None),
    }
    for name, module in stubs.items():
        monkeypatch.setitem(sys.modules, name, module)
    import shutter3d
    for name in ("ids", "kodi"):                 # imported afresh, against these stubs
        monkeypatch.delitem(sys.modules, "shutter3d." + name, raising=False)
        monkeypatch.delattr(shutter3d, name, raising=False)
    kodi = importlib.import_module("shutter3d.kodi")
    k = Kodi(tmp_path)
    if guisettings is not None:
        (tmp_path / "guisettings.xml").write_text(guisettings)
        k.paths[kodi.GUISETTINGS] = str(tmp_path / "guisettings.xml")
    for name, data in (kodi_films or {}).items():
        (tmp_path / name).write_text(json.dumps(data))
        k.paths["special://profile/" + name] = str(tmp_path / name)
    k.fa_depth = tmp_path / "fa_depth"
    monkeypatch.setattr(kodi, "rpc", k.rpc)
    monkeypatch.setattr(kodi, "FA_DEPTH", str(k.fa_depth))
    monkeypatch.setattr(kodi.xbmc, "getInfoLabel", lambda label: k.fps)
    monkeypatch.setattr(kodi.xbmcvfs, "translatePath", k.path)
    monkeypatch.setattr(kodi.core, "read_sysfs", lambda path: None)
    monkeypatch.setattr(kodi.core, "LENS_FILE", str(tmp_path / "run" / "lens"))
    monkeypatch.setattr(kodi.core, "TINT_FILE", str(tmp_path / "run" / "tint"))
    monkeypatch.setattr(kodi.core, "TRANSMISSION_FILE", str(tmp_path / "run" / "transmission"))
    monkeypatch.setattr(kodi.core, "SDR_FILE", str(tmp_path / "run" / "sdr_hdr"))
    for name, file in (("BOOST_FILE", "boost"), ("BOOST_TAKEN_FILE", "kodi_boost"),
                       ("BOOST_STATUS_FILE", "boost_status")):
        monkeypatch.setattr(kodi.core, name, str(tmp_path / "run" / file))
    Window.props = {}
    if not start:
        return kodi, None, k
    s = kodi.Service.__new__(kodi.Service)
    s.settings = kodi.Settings()
    s.link = types.SimpleNamespace(in_3d=False, set_delay=lambda value: None, state=lambda: {})
    s.delay = None
    s.item_rate = s.rate_seen = s.rate = None
    s.armed, s.hold_cancel = False, None
    s.adjust_from_manual = s.auto_seen = None
    s.published = s.labels = s.fs3d = None
    s.delays = kodi.film_rate_delays()
    s.in_use = s.delays["23.976"]
    s.films = kodi.films.Store(k.path(kodi.FILMS_FILE), [k.path(p) for p in kodi.KODI_FILMS])
    s.film = None
    s.depth = s.subtitle_depth = 0
    s.written = {}
    return kodi, s, k


def rates(base, **own):
    """Every film rate's delay: `base`, but `own` (r23p976=1300)."""
    names = ("23.976", "24", "25", "29.97", "30", "50", "59.94", "60")
    delays = dict.fromkeys(names, base)
    delays.update((name[1:].replace("p", "."), us) for name, us in own.items())
    return delays


def kept(tmp_path):
    return json.loads((tmp_path / "profile_addon_data_service.shutter3d.allolive_delays.json").read_text())


def tick(s, times=1):
    for _ in range(times):
        s._follow_rate()
        s._apply_delay()


def film(s, k, fps):
    """A new 3D film at <fps>, its rate settled."""
    s._player_event("Player.OnPlay")
    k.fps, s.link.in_3d = fps, True
    tick(s, 2)


def stop(s):
    s._player_event("Player.OnStop")
    s.link.in_3d = False
    tick(s)


def slide(s, what, value):
    s.onNotification("service.shutter3d.allolive", "Other.set_%s_%d" % (what, value), "")


def test_film_rate(monkeypatch, tmp_path):
    film_rate = service(monkeypatch, tmp_path)[0].film_rate
    assert film_rate("23.976") == "23.976"
    assert film_rate("23.97") == "23.976"        # measured
    assert film_rate("24") == "24"
    assert film_rate("29.97") == "29.97"
    assert film_rate("47.952") == "47.952"
    assert film_rate("0") is None and film_rate("") is None


def test_each_rate_keeps_its_delay(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    applied = []
    s.link.set_delay = applied.append
    film(s, k, "23.976")
    s._set_rate_delay("23.976", 1500)               # over the film
    assert s.delays == rates(0, r23p976=1500) and applied[-1] == 1500
    stop(s)
    film(s, k, "25")
    assert s.in_use == 0
    s._set_rate_delay("25", 900)
    stop(s)
    film(s, k, "23.976")                           # back to a 23.976 film
    assert s.in_use == 1500 and s.delay == 1500
    assert kept(tmp_path) == rates(0, r23p976=1500, r25=900)
    stop(s)
    film(s, k, "47.952")                           # a rate without a row: the nearest one's
    s._set_rate_delay("50", 700)
    assert s.in_use == 700 and s.delays == rates(0, r23p976=1500, r25=900, r50=700)


def test_the_rate_settles_once_per_film(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    s.delays, s.in_use = rates(0, r23p976=1500, r25=900), 0
    k.fps, s.link.in_3d = "0", True                # Kodi has no rate yet
    s._player_event("Player.OnPlay")
    tick(s, 3)
    assert s.rate is None and s.in_use == 0 and s.delays == rates(0, r23p976=1500, r25=900)
    k.fps = "25"
    tick(s)                                        # once is not settled
    assert s.in_use == 0
    tick(s)
    assert s.in_use == 900
    k.fps = "24.5"                                 # a measured rate later in the film
    tick(s, 3)
    assert s.rate == "25" and s.in_use == 900


def test_the_one_delay_of_before_goes_to_each_rate_without_its_own(monkeypatch, tmp_path):
    (tmp_path / "profile_addon_data_service.shutter3d.allolive_delays.json").write_text(
        json.dumps({"23.976": 100, "24": 500, "30": 100, "last": 100}))
    kodi, s, k = service(monkeypatch, tmp_path, guisettings="<settings/>")
    assert s.delays == rates(100, r24=500) and kept(tmp_path) == rates(100, r24=500)
    film(s, k, "25")
    assert s.in_use == 100
    stop(s)
    film(s, k, "24")
    assert s.in_use == 500
    kodi, s, k = service(monkeypatch, tmp_path)     # the next start: nothing to take over
    assert s.delays == rates(100, r24=500) and "last" not in kept(tmp_path)


def test_the_delay_kodi_kept_is_taken_once(monkeypatch, tmp_path):
    gui = ('<settings version="2">\n    <setting id="videoscreen.fs3ddelay">-1300</setting>\n'
           '    <setting id="videoscreen.fs3ddelayx">9</setting>\n</settings>\n')
    kodi, s, k = service(monkeypatch, tmp_path, guisettings=gui)
    assert s.delays == rates(-1300) and kept(tmp_path) == rates(-1300)
    s._set_rate_delay("25", 200)
    kodi, s, k = service(monkeypatch, tmp_path, guisettings=gui)     # the next start
    assert s.delays == rates(-1300, r25=200)       # its own, not Kodi's again


def test_the_per_rate_delays_win_over_kodi(monkeypatch, tmp_path):
    (tmp_path / "profile_addon_data_service.shutter3d.allolive_delays.json").write_text(
        json.dumps({"25": 900}))
    gui = '<settings><setting id="videoscreen.fs3ddelay" default="true">700</setting></settings>'
    kodi, s, k = service(monkeypatch, tmp_path, guisettings=gui)
    assert s.delays == rates(700, r25=900)
    film(s, k, "25")
    assert s.in_use == 900


def test_without_kodi_delay_it_starts_at_0(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path, guisettings="<settings/>")
    assert s.delays == rates(0) and s.in_use == 0


def test_the_delay_kodi_dropped_is_taken_from_a_copy(monkeypatch, tmp_path):
    gui = '<settings version="2">\n    <setting id="videoscreen.fs3ddelay">-900</setting>\n</settings>\n'
    for copy in ("guisettings.xml.fs3d-bak", "guisettings.xml.yse-bak"):
        d = tmp_path / copy.replace(".", "_")
        d.mkdir()
        (d / copy).write_text(gui)
        kodi, s, k = service(monkeypatch, d, guisettings="<settings/>", start=False)
        k.paths["special://profile/" + copy] = str(d / copy)
        assert kodi.kodi_delay() == -900
    d = tmp_path / "own"
    d.mkdir()
    (d / "guisettings.xml.yse-bak").write_text(gui)
    kodi, s, k = service(monkeypatch, d, guisettings=gui.replace("-900", "400"), start=False)
    k.paths["special://profile/guisettings.xml.yse-bak"] = str(d / "guisettings.xml.yse-bak")
    assert kodi.kodi_delay() == 400                # Kodi's own file first


def test_a_subtitle_depth_left_from_an_earlier_session_is_reset_at_start(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    k.settings["subtitles.stereoscopicdepthoffset"] = 7    # a crash during a film, say
    s._apply_depths()                               # what run() does first
    assert k.settings["subtitles.stereoscopicdepthoffset"] == 0


def test_a_film_keeps_its_depths(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    k.file = "nfs://nas/films/a.mkv"
    s._player_event("Player.OnPlay")
    s._player_event("Player.OnAVStart")
    assert s.film == k.file and (s.depth, s.subtitle_depth) == (0, 0)
    slide(s, "depth", 4)
    assert k.fa_depth.read_text() == "-4"          # at once, the driver's sign
    slide(s, "subtitledepth", -3)
    assert k.settings["subtitles.stereoscopicdepthoffset"] == -3
    slide(s, "depth", 99)
    assert s.depth == 20 and k.fa_depth.read_text() == "-20"
    s._publish()
    assert Window.props["service.shutter3d.allolive.depth"] == "20 px closer"
    assert Window.props["service.shutter3d.allolive.subtitledepth"] == "3 px further"
    stop(s)                                         # kept, and 0 between films
    assert k.fa_depth.read_text() == "0" and k.settings["subtitles.stereoscopicdepthoffset"] == 0
    assert s.films.get(k.file) == (20, -3)
    kodi, s, k2 = service(monkeypatch, tmp_path)     # the next start
    k2.file = "nfs://nas/films/a.mkv"
    s._player_event("Player.OnPlay")
    s._player_event("Player.OnAVStart")
    assert (s.depth, s.subtitle_depth) == (20, -3) and k2.fa_depth.read_text() == "-20"


def test_a_film_at_0_is_dropped(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    s.films.set("a", 3, 0)
    k.file = "a"
    s._player_event("Player.OnAVStart")
    slide(s, "depth", 0)
    s._player_event("Player.OnPlay")               # another item in its place: the same as a stop
    stored = json.loads(open(k.path(kodi.FILMS_FILE)).read())
    assert stored == {}


def test_the_depths_wait_for_a_film(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    slide(s, "depth", 4)                            # nothing playing
    assert s.depth == 0 and not k.fa_depth.exists()


def test_kodi_depths_are_taken_once(monkeypatch, tmp_path):
    kodi_films = {"films.json": {"a": {"picture": 4, "subtitles": -2, "bdregion": "B"},
                                 "b": {"bdregion": "A"}, "c": {"picture": 0}},
                  "stereodepth.json": {"a": 9, "d": -5, "e": {"picture": 2, "subtitles": 1},
                                       "f": True}}
    kodi, s, k = service(monkeypatch, tmp_path, kodi_films=kodi_films)
    assert s.films.films == {"a": {"picture": 4, "subtitles": -2}, "d": {"picture": -5},
                             "e": {"picture": 2, "subtitles": 1}}
    (tmp_path / "films.json").write_text(json.dumps({"g": {"picture": 1}}))
    kodi, s, k = service(monkeypatch, tmp_path, kodi_films=None)
    s2 = kodi.films.Store(k.path(kodi.FILMS_FILE), [str(tmp_path / "films.json")])
    assert "g" not in s2.films and "a" in s2.films  # its own file exists: Kodi's not read again
    assert json.loads((tmp_path / "films.json").read_text()) == {"g": {"picture": 1}}   # never written


def test_the_skin_labels(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    s._publish()
    assert "service.shutter3d.allolive.delay" not in Window.props
    assert Window.props["service.shutter3d.allolive.depth"] == "0 px"
    assert Window.props["service.shutter3d.allolive.active"] == ""
    monkeypatch.setattr(kodi.core, "read_sysfs", lambda path: "on 23.976 95.904 1080p120hz 120 4 8000"
                        if path == kodi.core.FS3D_STATE else None)
    s._follow_3d()
    s._publish()
    assert Window.props["service.shutter3d.allolive.active"] == "true"
    state = json.loads(Window.props["service.shutter3d.allolive.state"])
    assert (state["delay"], state["depth"], state["subtitledepth"]) == (0, 0, 0)


def test_a_refused_subtitle_depth_is_not_fatal(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    del k.settings["subtitles.stereoscopicdepthoffset"]          # a Kodi without it
    k.file = "a"
    s._player_event("Player.OnAVStart")
    slide(s, "subtitledepth", 2)
    slide(s, "depth", 3)
    assert k.fa_depth.read_text() == "-3" and s.subtitle_depth == 2


def test_the_delay_message():
    from shutter3d import core
    assert core.delay_message("23.976", -400) == "delay_23p976_-400"
    assert core.parse_delay_message("delay_23p976_-400") == ("23.976", -400)
    assert core.parse_delay_message("delay_25_900") == ("25", 900)
    assert core.parse_delay_message("test_96000") is None
    assert core.parse_delay_message("delay_25_x") is None
    assert core.clamp_delay(1234) == 1200
    assert core.clamp_delay(-99999) == core.DELAY_MIN_US


def test_the_emitter_gets_the_delay_within_a_frame():
    from shutter3d import core
    frame = 1e9 / core.display_mhz(23.976)
    assert core.emitter_delay(-400, "23.976") == -400
    assert core.emitter_delay(11000, "23.976") == round(11000 - 2 * frame)   # two frames earlier
    for us in (core.DELAY_MIN_US, core.DELAY_MAX_US):
        assert abs(core.emitter_delay(us, "23.976")) <= frame


def test_a_delay_set_in_the_settings(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    applied = []
    s.link.set_delay = applied.append
    s._publish = lambda: None                      # the screen's state: not under test
    s.onNotification("service.shutter3d.allolive", "Other.delay_25_900", "")
    assert s.delays == rates(0, r25=900) and kept(tmp_path) == rates(0, r25=900)
    assert s.in_use == 0 and applied == [0]        # no 3D at 25 fps: kept for later
    film(s, k, "23.976")
    s.onNotification("service.shutter3d.allolive", "Other.delay_23p976_-460", "")
    assert s.delays["23.976"] == -500              # 100 us steps
    assert s.in_use == -500 and applied[-1] == -500   # playing at that rate: in use at once


def test_the_tuning_panel_has_the_lens_settings_reread(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    reread = []
    s.onSettingsChanged = lambda: reread.append(1)
    s._publish = lambda: None
    s.onNotification("service.shutter3d.allolive", "Other.lens", "")
    assert reread == [1]


def test_the_redraw_time_is_automatic_plus_the_adjustment(monkeypatch, tmp_path):
    vinfo = "height: %d\nhtotal: %d\nvtotal: %d\nvideo_clk: %d\n"
    VINFO_165, VINFO_GUI = vinfo % (1080, 2080, 1169, 401000), vinfo % (2160, 4400, 2250, 594000)
    kodi, s, k = service(monkeypatch, tmp_path)
    written = {}
    monkeypatch.setattr(kodi.ADDON, "setSettingInt", lambda key, value: written.__setitem__(key, value),
                        raising=False)
    sysfs = {kodi.core.DISPLAY_VINFO: VINFO_165}
    monkeypatch.setattr(kodi.core, "read_sysfs", sysfs.get)
    st = s.settings
    st.lens_closed, st.lens_redraw_adjust_us, st.lens_redraw_auto_us = True, 200, 8000
    st.lens_redraw_manual, st.lens_redraw_us = False, 8000
    assert s._opening() == 5900
    assert written == {}                           # not while the board is sent its window
    s._keep_redraw_settings()
    assert written == {"lens_redraw_auto_us": 5700}   # shown beside the adjustment
    written.clear()
    st.lens_redraw_auto_us = 5700
    s._opening()
    s._keep_redraw_settings()
    assert written == {}                           # unchanged: not written again

    sysfs[kodi.core.DISPLAY_VINFO] = VINFO_GUI          # the GUI's mode is no 3D base
    s._opening()
    s._keep_redraw_settings()
    assert written == {}


def test_an_old_manual_redraw_time_becomes_the_adjustment(monkeypatch, tmp_path):
    vinfo = "height: %d\nhtotal: %d\nvtotal: %d\nvideo_clk: %d\n"
    VINFO_165 = vinfo % (1080, 2080, 1169, 401000)
    kodi, s, k = service(monkeypatch, tmp_path)
    written = {}
    monkeypatch.setattr(kodi.ADDON, "setSettingInt", lambda key, value: written.__setitem__(key, value),
                        raising=False)
    monkeypatch.setattr(kodi.core, "read_sysfs", {kodi.core.DISPLAY_VINFO: VINFO_165}.get)
    st = s.settings
    st.lens_closed, st.lens_redraw_adjust_us, st.lens_redraw_auto_us = True, 0, 5700
    st.lens_redraw_manual, st.lens_redraw_us = True, 6500
    assert s._opening() == 6500                    # the same opening as before
    s._keep_redraw_settings()
    assert written == {"lens_redraw_adjust_us": 800, "lens_redraw_manual": 0}


def test_the_lens_window_under_the_driver_3d(monkeypatch, tmp_path):
    """The display shows Kodi's frame-packed mode; the window comes from the base that carries it."""
    vinfo_fp = "height: 2205\nhtotal: 2750\nvtotal: 2250\nvideo_clk: 148500\n"
    kodi, s, k = service(monkeypatch, tmp_path)
    written = {}
    monkeypatch.setattr(kodi.ADDON, "setSettingInt", lambda key, value: written.__setitem__(key, value),
                        raising=False)
    sysfs = {kodi.core.DISPLAY_VINFO: vinfo_fp,
             kodi.core.FS3D_STATE: "on 23.976 95.904 1080p165hz 165 4 5602"}
    monkeypatch.setattr(kodi.core, "read_sysfs", sysfs.get)
    st = s.settings
    st.lens_closed, st.lens_redraw_adjust_us, st.lens_redraw_auto_us = True, 200, 8000
    st.lens_redraw_manual, st.lens_redraw_us = False, 8000
    assert s._opening() == 5900
    s._keep_redraw_settings()
    assert written == {"lens_redraw_auto_us": 5700}


def test_kodi_is_told_the_lens_window_of_the_3d_base_only(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    s.link = types.SimpleNamespace(in_3d=False, set_delay=lambda value: None,
                                   state=lambda: {"kind": "pi"})
    s.settings.lens_closed, s.settings.lens_redraw_manual = True, False
    s.settings.lens_redraw_adjust_us, s.settings.lens_colour = -400, (100, 91, 105)
    s.settings.lens_transmission = 40
    s.settings.sdr_as_hdr = True
    lens, tint = tmp_path / "run" / "lens", tmp_path / "run" / "tint"
    s._publish()                                     # the menu: no window, the tint stands
    assert not lens.exists() and tint.read_text() == "1.000 0.910 1.050\n"
    assert (tmp_path / "run" / "transmission").read_text() == "0.400\n"
    assert (tmp_path / "run" / "sdr_hdr").read_text() == "1\n"
    state = ["on 23.976 95.904 1080p165hz 165 4 5601"]
    monkeypatch.setattr(kodi.core, "read_sysfs",
                        lambda path: state[0] if path == kodi.core.FS3D_STATE else None)
    s._follow_3d()
    s._publish()
    assert lens.read_text() == "5300\n"
    state[0] = "off"
    s._follow_3d()
    s._publish()
    assert not lens.exists()
    s.settings.lens_colour = (100, 100, 100)
    s._publish()
    assert not tint.exists()


def test_the_sdr_switch_is_taken_back(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    kind = ["pi"]
    s.link = types.SimpleNamespace(in_3d=False, set_delay=lambda value: None,
                                   state=lambda: {"kind": kind[0]})
    s.settings.lens_colour, s.settings.lens_transmission = (100, 100, 100), 100
    path = tmp_path / "run" / "sdr_hdr"
    for off in ("setting", "board", ""):
        kind[0], s.settings.sdr_as_hdr = "pi", True
        s._publish()
        assert path.read_text() == "1\n"
        if off == "setting":
            s.settings.sdr_as_hdr = False
        else:
            kind[0] = off
        s._publish()
        assert not path.exists(), off


def test_the_boost_switch_and_numbers(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    s.link = types.SimpleNamespace(in_3d=False, set_delay=lambda value: None,
                                   state=lambda: {"kind": "pi"})
    s.settings.lens_colour, s.settings.lens_transmission = (100, 100, 100), 100
    run = tmp_path / "run"
    s.settings.boost = True
    s._publish()
    assert not (run / "boost").exists()
    assert Window.props[kodi.NOBOOST_PROPERTY] == "true"
    s.settings.boost = False
    run.mkdir(exist_ok=True)
    (run / "kodi_boost").write_text("1\n")
    numbers = "film dv\nopen 24.6\nopen_us 5117\ntransmission 40\ncalculated 10.18\nboost 1\nmultiplier 10.18\npeak 2485\n"
    (run / "boost_status").write_text(numbers)
    s._publish()
    assert (run / "boost").read_text() == "0\n"
    assert not Window.props.get(kodi.NOBOOST_PROPERTY)
    kept = k.path(kodi.BOOST_KEPT_FILE)
    with open(kept) as f:
        assert f.read() == numbers
    (run / "boost_status").unlink()                  # a restart: the kept ones stay
    s._publish()
    assert os.path.exists(kept)


def test_what_kodi_was_told_goes_when_the_service_ends(monkeypatch, tmp_path):
    kodi, s, k = service(monkeypatch, tmp_path)
    run = tmp_path / "run"
    run.mkdir()
    for name in ("lens", "tint", "transmission", "sdr_hdr", "boost"):
        (run / name).write_text("1\n")
    quiet = types.SimpleNamespace(start=lambda: None, stop=lambda: None)
    s.link = types.SimpleNamespace(start=lambda: None, stop=lambda: None, state=lambda: {},
                                   set_delay=lambda value: None)
    s.booter = quiet
    s.entered_3d = types.SimpleNamespace(is_set=lambda: False)
    s.waitForAbort = lambda seconds: True                # Kodi is closing
    s._apply_delay = s._apply_depths = s._leave_film = lambda: None
    monkeypatch.setattr(kodi, "playing_video", lambda: False)
    s.run()
    assert not list(run.iterdir())

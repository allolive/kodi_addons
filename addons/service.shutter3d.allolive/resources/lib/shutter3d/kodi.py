"""Kodi side: the emitter on USB (a Raspberry Pi Zero W for Bluetooth glasses,
which the service boots with the firmware the add-on holds, or a VESA stereo
board) keeps the glasses in step whenever Kodi shows 3D frame-sequentially.
Kodi's own 3D modes switch the output; this follows. The service owns the
emitter; the screen (default.py) asks it through NotifyAll and reads its state
from a Home window property (ids.py).

The service also keeps:
- the 3D glasses delay of each film rate. The screen's drawing time takes a
  different share of the frame at each rate: the rate's own is put in use when
  3D starts at that rate; the screen and the test pattern set it;
- for the skin's buttons, which open sliders while 3D plays (default.py
  slider): the picture's 3D depth of each film, given to the driver
  (/sys/module/aml_media/parameters/fa_depth), which moves the eyes apart, and
  the subtitles' 3D depth of each film, given to Kodi, which adds it to the
  subtitles' own depth.
The depths are kept per film (films.py) when it stops, and are 0 between films.
"""

import json
import os
import re
import threading
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from . import board, core, films, pi
from .ids import (ACTIVE_PROPERTY, ADDON, ADDON_ID, BOOST_KEPT_FILE, DELAY_SETTING, DEPTH_PROPERTY,
                  FA_DEPTH, FILMS_FILE, GUISETTINGS, GUISETTINGS_COPIES, HOME, KIND_PROPERTY,
                  KODI_FILMS, NOBOOST_PROPERTY, STATE_PROPERTY, SUBTITLE_DEPTH_PROPERTY, SUBTITLE_DEPTH_SETTING, rpc)

TICK_S = 0.25                    # how soon the 3D state is seen
START_WAIT_S = 5.0               # a hold waits this long for the film to be playing
RATES = core.FILM_RATES + core.OTHER_RATES
DELAYS_FILE = "special://profile/addon_data/%s/delays.json" % ADDON_ID
LAST = "last"                    # delays.json before 0.1.31: a delay beside the film rates'


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[%s] %s" % (ADDON_ID, msg), level)


class Settings:
    def __init__(self):
        a = xbmcaddon.Addon()
        self.start_pause = a.getSettingNumber("start_pause")
        self.lens_closed = a.getSettingBool("lens_closed")
        self.lens_transmission = a.getSettingInt("lens_transmission")
        self.sdr_as_hdr = a.getSettingBool("sdr_as_hdr")
        self.boost = a.getSettingBool("boost_enabled")
        self.lens_colour = tuple(a.getSettingInt("lens_" + name)
                                 for name in ("red", "green", "blue"))
        self.lens_redraw_adjust_us = a.getSettingInt("lens_redraw_adjust_us")
        self.lens_redraw_auto_us = a.getSettingInt("lens_redraw_auto_us")
        # before 0.1.12: a manual redraw time in us, made an adjustment on the next 3D film
        self.lens_redraw_manual = a.getSettingInt("lens_redraw_manual") == 1
        self.lens_redraw_us = a.getSettingInt("lens_redraw_us")


class Service(xbmc.Monitor):
    # what Kodi was last told of the lenses; not yet said, so that the first
    # tick takes away a file a service that died left
    lens_written = -1                    # the lens window
    tint_written = ""                    # the lens colour
    sdr_written = ""                     # whether SDR 3D goes out as HDR
    transmission_written = ""            # how much an open lens lets through
    boost_written = ""                   # the boost switch
    boost_kept = ""                      # Kodi's numbers of the last boost, as kept
    noboost_said = None                  # whether the settings were told there is no switch
    tell_failed = False                  # said once

    def __init__(self):
        super().__init__()
        self.settings = Settings()
        self.entered_3d = threading.Event()      # set on the board's thread, acted on here
        boot_dir = os.path.join(xbmcvfs.translatePath(ADDON.getAddonInfo("path")), "resources", "firmware", "boot")
        self.booter = pi.Booter(boot_dir, log)
        self.link = board.BoardLink(log, self.entered_3d.set, opening=self._opening,
                                    expected_build=pi.bundled_build(boot_dir))
        self.published = None
        self.labels = None                       # the skin's properties, as last written
        self.delay = None                        # the emitter's delay, as last applied
        self.item_rate = None                    # the playing item's film rate, once known
        self.rate_seen = None                    # what Kodi said it was on the last tick
        self.rate = None                         # the film rate of the 3D playing, once known
        self.delays = film_rate_delays()         # film rate -> delay, one for every rate
        # the emitter's until a 3D film's rate is known; then that rate's
        self.in_use = self.delays[core.rate_name(core.FILM_RATES[0])]
        self.fs3d = None                         # the driver's 3D, while it plays (core.parse_fs3d_state)
        self.films = films.Store(xbmcvfs.translatePath(FILMS_FILE),
                                 [xbmcvfs.translatePath(p) for p in KODI_FILMS], log)
        self.film = None                         # the playing item's key in films, once known
        self.depth = self.subtitle_depth = 0     # its depths
        self.written = {}                        # what the driver and Kodi were last given
        self.armed = False                       # the playing item may still get its start pause
        self.hold_cancel = None                  # the running start pause's cancel
        self.adjust_from_manual = None           # the adjustment an old manual redraw time makes
        self.auto_seen = None                    # the automatic redraw time of the 3D base in use

    def onSettingsChanged(self):
        self.settings = Settings()
        self.link.set_opening()

    def _kodi_window(self):
        """The lens window Kodi is told: worked out from the 3D base the driver
        runs on now, so never one of the menu's mode; None outside 3D."""
        base = core.scan_picture_us(self.fs3d)
        if base is None:
            return None
        s = self.settings
        adjust = s.lens_redraw_adjust_us
        if s.lens_redraw_manual:
            adjust = core.snap(s.lens_redraw_us - base, core.ADJUST_STEP_US,
                               core.ADJUST_MIN_US, core.ADJUST_MAX_US)
        return core.opening(s.lens_closed, adjust, base)

    def _opening(self):
        """The lens window for the emitter, from the settings and the HDMI
        mode in use (read each time: 3D switches the mode)."""
        s = self.settings
        fs3d = core.parse_fs3d_state(core.read_sysfs(core.FS3D_STATE))
        timing = core.parse_vinfo(core.read_sysfs(core.DISPLAY_VINFO))
        # under the driver's 3D the mode is the 3D one Kodi asked for, not the base sent
        base = core.picture_now_us(fs3d, timing)
        picture = base if fs3d else core.picture_us(timing)
        if base is not None:
            self.auto_seen = base
        if s.lens_redraw_manual and base is not None:
            # an old manual time, on the base it was set for: the same opening now
            self.adjust_from_manual = core.snap(
                s.lens_redraw_us - base, core.ADJUST_STEP_US,
                core.ADJUST_MIN_US, core.ADJUST_MAX_US)
            return core.opening(s.lens_closed, self.adjust_from_manual, picture)
        return core.opening(s.lens_closed, s.lens_redraw_adjust_us, picture)

    def _keep_redraw_settings(self):
        """Written here, after the board has its window, not while sending it:
        the automatic redraw time of the 3D base in use, shown in the settings
        beside the adjustment, and the adjustment an old manual redraw time
        makes (the same opening)."""
        auto, self.auto_seen = self.auto_seen, None
        if auto is not None and auto != self.settings.lens_redraw_auto_us:
            ADDON.setSettingInt("lens_redraw_auto_us", auto)
        us, self.adjust_from_manual = self.adjust_from_manual, None
        if us is not None:
            ADDON.setSettingInt("lens_redraw_adjust_us", us)
            ADDON.setSettingInt("lens_redraw_manual", 0)
            log("the manual redraw time is now an adjustment of %+d us" % us)

    def onNotification(self, sender, method, data):
        if sender == "xbmc":
            self._player_event(method)
            return
        if sender != ADDON_ID:
            return
        delay = core.parse_delay_message(method[6:]) if method.startswith("Other.") else None
        chosen = core.parse_set_message(method[6:]) if method.startswith("Other.") else None
        if delay:
            self._set_rate_delay(*delay)
        elif chosen:
            self._set(*chosen)
        elif method == "Other.lens":                     # the tuning panel changed them
            self.onSettingsChanged()
        else:
            return
        self._publish()                                  # the screen sees it at once

    def _set_rate_delay(self, rate, us):
        """A delay for a film rate, from the screen or the tuning panel: kept,
        and in use at once if 3D plays at that rate."""
        us = core.clamp_delay(us)
        self.delays[rate] = us
        if self.rate is not None and core.delay_key(self.delays, self.rate) == rate:
            self.in_use = us
        save_delays(self.delays)
        log("%s fps: 3D glasses delay set to %d us" % (rate, us))
        self._apply_delay()

    def _set(self, what, value):
        """A slider's step (default.py slider): in use at once. The depths are the
        film's, kept when it stops; without a film they stay 0."""
        if self.film is not None:
            if what == "depth":
                self.depth = core.clamp_depth(value)
            else:
                self.subtitle_depth = core.clamp_depth(value)
            self._apply_depths()

    def _player_event(self, method):
        """One start pause per item. Anything the viewer (or Kodi) does to the
        player while it holds ends the hold without a resume of ours. The
        film's depths are put in use once its picture starts and kept when it
        is left (stopped, or another item started in its place)."""
        if method in ("Player.OnPlay", "Player.OnStop", "Player.OnResume"):
            self._cancel_hold()
        if method in ("Player.OnPlay", "Player.OnStop"):
            self.item_rate = self.rate_seen = None
            self.armed = method == "Player.OnPlay"
            self._leave_film()
        elif method == "Player.OnAVStart" and self.film is None:
            self._enter_film()

    def _enter_film(self):
        now = playing_video()
        if not now or not now[1]:
            return
        self.film = now[1]
        self.depth, self.subtitle_depth = self.films.get(self.film)
        if self.depth or self.subtitle_depth:
            log("3D depth %d px, subtitles %d px for this film" % (self.depth, self.subtitle_depth))
        self._apply_depths()

    def _leave_film(self):
        if self.film is not None:
            self.films.set(self.film, self.depth, self.subtitle_depth)
        self.film = None
        self.depth = self.subtitle_depth = 0
        self._apply_depths()

    def _apply_depths(self):
        """The picture's depth to the driver, as Kodi gave it: the opposite of the
        depth, in pixels one eye's picture is placed right of the other's. The
        subtitles' to Kodi. Each only when it changed."""
        if self.written.get("depth") != self.depth:
            try:
                with open(FA_DEPTH, "w") as f:
                    f.write("%d" % -self.depth)
                self.written["depth"] = self.depth
            except OSError as e:
                log("cannot set the 3D depth: %s" % e, xbmc.LOGWARNING)
        if self.written.get("subtitles") != self.subtitle_depth:
            if rpc("Settings.SetSettingValue", setting=SUBTITLE_DEPTH_SETTING,
                   value=self.subtitle_depth) is True:
                self.written["subtitles"] = self.subtitle_depth
            elif "subtitles" not in self.written:
                log("Kodi has no %s: the subtitles' 3D depth is not applied"
                    % SUBTITLE_DEPTH_SETTING, xbmc.LOGWARNING)
                self.written["subtitles"] = None

    def _cancel_hold(self):
        if self.hold_cancel is not None:
            self.hold_cancel.set()
            self.hold_cancel = None

    def _start_hold(self):
        """The box started reporting eyes: hold the picture while the glasses
        find the emitter. The eyes keep alternating on the paused picture, so
        the glasses sync and no part of the film is missed."""
        seconds = self.settings.start_pause
        if seconds <= 0 or not self.armed:
            return
        self.armed = False
        self.hold_cancel = cancel = threading.Event()
        threading.Thread(target=hold, args=(seconds, cancel), daemon=True).start()

    def _apply_delay(self):
        """The delay in use to the emitter, within a frame of the rate playing."""
        sent = core.emitter_delay(self.in_use, self.rate)
        if sent != self.delay:
            self.delay = sent
            self.link.set_delay(sent)

    def _follow_rate(self):
        """On 3D, put the film rate's delay in use. The rate is read once per item, when
        Kodi gives the same one twice in a row: it can start at 0, and be replaced by a
        measured one during the film."""
        if not self.link.in_3d:
            self.rate = None
            return
        if self.rate is not None:
            return
        if self.item_rate is None:
            rate = film_rate(xbmc.getInfoLabel("Player.Process(VideoFPS)"))
            if rate is None or rate != self.rate_seen:
                self.rate_seen = rate
                return
            self.item_rate = rate
        rate = self.item_rate
        key = core.delay_key(self.delays, rate)
        self.in_use = self.delays[key]
        log("%s fps: 3D glasses delay %d us" % (rate, self.in_use))
        self.rate = rate

    def _follow_3d(self):
        self.fs3d = core.parse_fs3d_state(core.read_sysfs(core.FS3D_STATE))

    def _publish(self):
        labels = {DEPTH_PROPERTY: core.depth_label(self.depth),
                  SUBTITLE_DEPTH_PROPERTY: core.depth_label(self.subtitle_depth),
                  ACTIVE_PROPERTY: "true" if self.fs3d else ""}
        if labels != self.labels:
            home = xbmcgui.Window(HOME)
            for name, value in labels.items():
                home.setProperty(name, value)
            self.labels = labels
        state = self.link.state()
        self._tell_kodi(state.get("kind", ""))
        self._keep_boost()
        state["delays"] = self.delays
        state.update(delay=self.in_use, depth=self.depth, subtitledepth=self.subtitle_depth,
                     film=self.film is not None)
        kind = state.get("kind", "")
        state = json.dumps(state, sort_keys=True)
        if state != self.published:
            home = xbmcgui.Window(HOME)
            home.setProperty(STATE_PROPERTY, state)
            home.setProperty(KIND_PROPERTY, kind)    # the settings grey out what this emitter ignores
            self.published = state

    def _tell_kodi(self, kind):
        """The lens window and colour into the files Kodi reads, as they change."""
        lens = core.lens_told(kind, self._kodi_window())
        tint = core.tint_told(kind, *self.settings.lens_colour)
        passes = core.transmission_told(kind, self.settings.lens_transmission)
        sdr = core.sdr_told(kind, self.settings.sdr_as_hdr)
        boost = core.boost_told(kind, self.settings.boost)
        failed = False
        if boost != self.boost_written:
            if core.tell(boost, core.BOOST_FILE):
                self.boost_written = boost
            else:
                failed = True
        if sdr != self.sdr_written:
            if core.tell(sdr, core.SDR_FILE):
                self.sdr_written = sdr
            else:
                failed = True
        if passes != self.transmission_written:
            if core.tell(passes, core.TRANSMISSION_FILE):
                self.transmission_written = passes
            else:
                failed = True
        if lens != self.lens_written:
            if core.tell_lens(lens):
                self.lens_written = lens
            else:
                failed = True
        if tint != self.tint_written:
            if core.tell(tint, core.TINT_FILE):
                self.tint_written = tint
            else:
                failed = True
        if failed and not self.tell_failed:
            self.tell_failed = True
            log("could not write what Kodi is told about the lenses")

    def _keep_boost(self):
        """Kodi's numbers of the last boost into the add-on's own file, and the settings
        told when this system has no boost switch."""
        none = "" if core.boost_taken() else "true"
        if none != self.noboost_said:
            xbmcgui.Window(HOME).setProperty(NOBOOST_PROPERTY, none)
            self.noboost_said = none
        text = core.read_text(core.BOOST_STATUS_FILE)
        if text != self.boost_kept and core.parse_boost_status(text):
            if core.tell(text.rstrip("\n"), xbmcvfs.translatePath(BOOST_KEPT_FILE)):
                self.boost_kept = text

    def run(self):
        log("started")
        self._apply_delay()
        self._apply_depths()                     # 0 until a film's picture starts
        if playing_video():                      # started during a film (an update)
            self._enter_film()
        self.booter.start()
        self.link.start()
        try:
            while not self.waitForAbort(TICK_S):
                if self.entered_3d.is_set():
                    self.entered_3d.clear()
                    self._start_hold()
                self._follow_rate()
                self._apply_delay()
                self._follow_3d()
                self._keep_redraw_settings()
                self._publish()
        finally:
            # first, and however the loop ends: without them Kodi leaves films as authored
            core.tell_lens(None)
            core.tell(None, core.TINT_FILE)
            core.tell(None, core.TRANSMISSION_FILE)
            core.tell(None, core.SDR_FILE)
            core.tell(None, core.BOOST_FILE)
        # a running hold sees the abort too and gives the film back
        self._leave_film()
        self.link.stop()
        self.booter.stop()
        for name in (STATE_PROPERTY, KIND_PROPERTY, DEPTH_PROPERTY,
                     SUBTITLE_DEPTH_PROPERTY, ACTIVE_PROPERTY, NOBOOST_PROPERTY):
            xbmcgui.Window(HOME).clearProperty(name)
        log("stopped")


def film_rate(label):
    """The film rate Kodi reports, as the name of the nearest common rate
    ("23.976", "25"), or None."""
    try:
        fps = float(label)
    except ValueError:
        return None
    if fps <= 0:
        return None
    near = min(RATES, key=lambda r: abs(r - fps))
    return core.rate_name(near if abs(near - fps) < 0.003 * near else round(fps, 3))


def load_delays():
    """(film rate -> delay, the one delay kept beside them before 0.1.31 or None)."""
    try:
        with open(xbmcvfs.translatePath(DELAYS_FILE)) as f:
            delays = json.load(f)
    except (OSError, ValueError):
        return {}, None
    if not isinstance(delays, dict):
        return {}, None
    delays = {k: v for k, v in delays.items()
              if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool)}
    last = delays.pop(LAST, None)
    return delays, None if last is None else core.clamp_delay(last)


def film_rate_delays():
    """The delay of every film rate. A rate without its own takes the one delay kept
    before 0.1.31, else the one Kodi kept (0 without one), so nothing changes in effect."""
    delays, last = load_delays()
    missing = [name for name in map(core.rate_name, RATES) if name not in delays]
    if missing:
        base = kodi_delay() if last is None else last
        delays.update((name, base) for name in missing)
    if missing or last is not None:
        save_delays(delays)
    return delays


def save_delays(delays):
    path = xbmcvfs.translatePath(DELAYS_FILE)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".new", "w") as f:
            json.dump(delays, f, sort_keys=True)
        os.replace(path + ".new", path)
    except OSError as e:
        log("could not save the delays per frame rate: %s" % e, xbmc.LOGWARNING)


def kodi_delay():
    """The 3D glasses delay Kodi kept in its settings file, else in the first
    copy of it that has one; 0 without one."""
    for path in (GUISETTINGS,) + GUISETTINGS_COPIES:
        try:
            with open(xbmcvfs.translatePath(path), encoding="utf-8") as f:
                text = f.read()
        except OSError:
            continue
        m = re.search(r'<setting id="%s"[^>]*>\s*(-?\d+)\s*</setting>' % re.escape(DELAY_SETTING), text)
        if m:
            us = core.clamp_delay(int(m.group(1)))
            log("the 3D glasses delay Kodi kept: %d us (%s)" % (us, path))
            return us
    return 0


def playing_video():
    """(player id, file, speed) of the video player, or None."""
    for p in rpc("Player.GetActivePlayers") or []:
        if p.get("type") == "video":
            pid = p["playerid"]
            speed = (rpc("Player.GetProperties", playerid=pid, properties=["speed"]) or {}).get("speed")
            item = (rpc("Player.GetItem", playerid=pid, properties=["file"]) or {}).get("item") or {}
            return pid, item.get("file"), speed
    return None


def hold(seconds, cancel):
    """Pause for <seconds>, then play the same item again, unless the hold was
    cancelled meanwhile (stop, another item, the viewer's own play). It waits
    first for the film to be playing: Kodi pauses it while it asks for the 3D
    mode, and a film the viewer paused is left alone."""
    monitor = xbmc.Monitor()
    deadline = time.monotonic() + START_WAIT_S
    while True:
        if cancel.is_set():
            return
        now = playing_video()
        if now and now[2] == 1:
            break
        if time.monotonic() > deadline or monitor.waitForAbort(0.1):
            return
    player, file, _ = now
    rpc("Player.PlayPause", playerid=player, play=False)
    log("3D start: paused %.1f s for the glasses" % seconds)
    end = time.monotonic() + seconds
    while not cancel.is_set() and time.monotonic() < end:
        if monitor.waitForAbort(min(0.1, max(0.0, end - time.monotonic()))):
            break                                # shutting down: still give the film back
    if cancel.is_set():
        return
    now = playing_video()
    if now and now[0] == player and now[1] == file and now[2] == 0:
        rpc("Player.PlayPause", playerid=player, play=True)

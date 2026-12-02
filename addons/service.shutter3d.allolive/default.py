"""Programs -> Active 3D for VRR displays: the emitter's status, the glasses test and the
test pattern. The window stays up; the service owns the emitter and does what
the buttons ask. The eye switch delay is the 3D glasses delay the service keeps
for each film rate, set while 3D plays (over the test pattern, or with the
skin's buttons in the video stream dialog and the player's video settings).

RunScript(service.shutter3d.allolive,slider,<delay|depth|subtitledepth>) opens
the slider the skin's buttons show while 3D plays; RunScript(...,delay) the
delay of each film rate."""

import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "lib"))

import xbmc  # noqa: E402
import xbmcgui  # noqa: E402

from shutter3d import core  # noqa: E402
from shutter3d.ids import ADDON, FS3D_CONTROL_SETTING, read_state, rpc, tell_service  # noqa: E402
from shutter3d.status import GLASSES, summary  # noqa: E402

NAME = ADDON.getAddonInfo("name").replace(" (allolive)", "")
MEDIA = os.path.join(ADDON.getAddonInfo("path"), "resources", "media")
# film rate -> the refresh the box shows it at in 3D, in mHz; a test pattern for
# each, crosstalk-<rate>.3D.SBS.mkv
RATES = {core.rate_name(fps): core.display_mhz(fps) for fps in core.FILM_RATES}
# Kodi's preferred 3D mode, and its Hardware based mode in it and in GUI.SetStereoscopicMode:
# frame-sequential 3D on a VRR display while the yacer control is on
MODE_SETTING, HARDWARE, HARDWARE_NAME = "videoscreen.preferedstereoscopicmode", 8, "hardware_based"
BACK = (xbmcgui.ACTION_PARENT_DIR, xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK)


class Main(xbmcgui.WindowXMLDialog):
    """Status on the left, the buttons on the right."""
    TEST, PATTERN_BUTTON, SETTINGS, CLOSE = 11, 12, 13, 14
    LABELS = (28, 30, TEST)                  # the rest are textboxes
    WINDOW = "Window.IsActive(script-shutter3d-main.xml)"

    def __init__(self, *args, **kwargs):
        self.next = None
        self.open = False
        self.header = "3D glasses  -  version %s" % \
            ADDON.getAddonInfo("version")
        self.texts = {}                      # what each control shows, sent only on change
        self.state = {}

    def onInit(self):
        self.open = True
        self.texts = {}                      # the controls start from the window's XML
        self.refresh()
        threading.Thread(target=self.follow, daemon=True).start()

    def onAction(self, action):
        if action.getId() in BACK + (xbmcgui.ACTION_STOP,):
            self.close()

    def show(self, texts):
        for control, value in texts.items():
            if self.texts.get(control) == value:
                continue
            self.texts[control] = value
            if control in self.LABELS:
                self.getControl(control).setLabel(value)
            else:
                self.getControl(control).setText(value)

    def test_label(self, on):
        return "Stop glasses test" if on else "Test glasses"

    def refresh(self):
        self.state = read_state()
        colour, title, detail = summary(self.state)
        self.show({28: self.header,
                   30: "[COLOR %s]●[/COLOR]  %s" % (colour, title),
                   31: detail,
                   40: GLASSES,
                   self.TEST: self.test_label(self.state.get("test_hz"))})

    def follow(self):
        """The board comes and goes and 3D starts while the window is up."""
        monitor, gone = xbmc.Monitor(), 0
        while self.open and not monitor.waitForAbort(1):
            gone = 0 if xbmc.getCondVisibility(self.WINDOW) else gone + 1
            if gone >= 3:
                self.close()
            elif self.open:
                self.refresh()

    def onClick(self, control):
        if control == self.TEST:
            if self.state.get("test_hz"):
                tell_service("test_off")
            else:
                rate = pick_rate("Test the glasses at which rate?")
                if rate is None:
                    return
                tell_service("test_%d" % RATES[rate])
            want = not self.state.get("test_hz")
            self.state["test_hz"] = want
            self.show({self.TEST: self.test_label(want)})   # follow() confirms within a second
        elif control in (self.PATTERN_BUTTON, self.SETTINGS):
            self.next = "pattern" if control == self.PATTERN_BUTTON else "settings"
            self.close()
        elif control == self.CLOSE:
            self.close()

    def close(self):
        self.open = False
        super().close()


class Tune(xbmcgui.WindowXMLDialog):
    """Over the playing test pattern: the Settings page's lens settings and
    the 3D glasses delay for the pattern's rate, with their labels, ranges,
    steps and help, applied as they change. Left/Right change the focused
    value, Select toggles, Back or Stop ends the pattern."""
    DELAY, CLOSED, REDRAW, BOARD_INFO = 41, 42, 44, 45
    TITLE, HELP = 50, 60
    HELP_IDS = {DELAY: 30031, CLOSED: 30022, REDRAW: 30028, BOARD_INFO: 30022}

    def __init__(self, *args, **kwargs):
        self.rate = kwargs.get("rate")
        self.pattern = pattern_file(self.rate)
        self.player = xbmc.Player()
        self.open = False
        self.texts = {}
        self.focused = None

    def onInit(self):
        self.open = True
        self.texts = {}
        self.focused = None
        self.getControl(self.TITLE).setLabel("%s  -  %s fps test pattern" % (
            ADDON.getLocalizedString(30020), self.rate))
        self.getControl(self.BOARD_INFO).setEnabled(False)
        self.refresh()
        threading.Thread(target=self.follow, daemon=True).start()

    def row(self, control, label, value=""):
        if self.texts.get(control) != (label, value):
            self.texts[control] = (label, value)
            self.getControl(control).setLabel(label, label2=value)

    def refresh(self, delay=None):
        """The rows as the settings are now, shown as the Settings page shows
        them (the redraw rows only where it shows them)."""
        pi = read_state().get("kind") != "board"
        closed = ADDON.getSettingBool("lens_closed")
        adjust = ADDON.getSettingInt("lens_redraw_adjust_us")
        self.row(self.DELAY, "%s (%s fps)" % (ADDON.getLocalizedString(30030).rstrip("…."), self.rate),
                 "%d µs" % (self.delay() if delay is None else delay))
        self.row(self.BOARD_INFO, ADDON.getLocalizedString(30029))
        self.row(self.CLOSED, ADDON.getLocalizedString(30021), "On" if closed else "Off")
        self.row(self.REDRAW, ADDON.getLocalizedString(30032), "%d µs %s %d µs" % (
            redraw_auto_us(), "-" if adjust < 0 else "+", abs(adjust)))
        for control, visible in ((self.BOARD_INFO, not pi), (self.CLOSED, pi), (self.REDRAW, pi and closed)):
            if self.texts.get(("visible", control)) != visible:
                self.texts[("visible", control)] = visible
                self.getControl(control).setVisible(visible)
        focused = self.getFocusId()
        if focused != self.focused and focused in self.HELP_IDS:
            self.focused = focused
            self.getControl(self.HELP).setText(ADDON.getLocalizedString(self.HELP_IDS[focused]))

    def follow(self):
        """Closes when the pattern stops; shows changes made elsewhere."""
        monitor = xbmc.Monitor()
        while self.open and not monitor.waitForAbort(0.5):
            if not playing_pattern(self.player, self.pattern):
                self.open = False
                self.close()
            elif self.open:
                self.refresh()

    def delay(self):
        """The delay kept for the pattern's rate, or the one in use where it starts."""
        state = read_state()
        return (state.get("delays") or {}).get(self.rate, delay_in_use(state))

    def change(self, control, step):
        """step: -1 (Left), +1 (Right) or 0 (Select)."""
        if control == self.DELAY and step:
            us = core.clamp_delay(self.delay() + step * core.DELAY_STEP_US)
            tell_service(core.delay_message(self.rate, us))     # the service keeps and applies it
            self.refresh(us)
            return
        if control == self.CLOSED:
            ADDON.setSettingBool("lens_closed", not ADDON.getSettingBool("lens_closed"))
        elif control == self.REDRAW and step:
            ADDON.setSettingInt("lens_redraw_adjust_us", core.snap(
                ADDON.getSettingInt("lens_redraw_adjust_us") + step * core.ADJUST_STEP_US,
                core.ADJUST_STEP_US, core.ADJUST_MIN_US, core.ADJUST_MAX_US))
        else:
            return
        tell_service("lens")                     # the service rereads them at once
        self.refresh()

    def onClick(self, control):
        self.change(control, 0)

    def onAction(self, action):
        action_id = action.getId()
        if action_id in BACK + (xbmcgui.ACTION_STOP,):
            self.finish()
        elif action_id in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT):
            self.change(self.getFocusId(), -1 if action_id == xbmcgui.ACTION_MOVE_LEFT else 1)
        elif action_id in (xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN):
            self.refresh()                       # the help follows the focus

    def finish(self):
        self.open = False
        if playing_pattern(self.player, self.pattern):
            self.player.stop()
        self.close()


def wait_until(done, seconds=10.0):
    """Polls done() every 0.1 s: True once it is, False on timeout or abort."""
    monitor = xbmc.Monitor()
    for _ in range(int(seconds * 10)):
        if done():
            return True
        if monitor.waitForAbort(0.1):
            return False
    return False


def tune(rate):
    """The tuning panel once the pattern is on screen."""
    wait_until(lambda: xbmc.getCondVisibility("Window.IsActive(fullscreenvideo)"))
    if xbmc.Monitor().abortRequested() or not playing_pattern(xbmc.Player(), pattern_file(rate)):
        return
    window = Tune("script-shutter3d-tune.xml", ADDON.getAddonInfo("path"), "Default", "1080i",
                  rate=rate)
    window.doModal()
    del window


def pick_rate(heading):
    """The film rate the viewer picks, or None."""
    rates = list(RATES)
    chosen = xbmcgui.Dialog().select(
        heading, ["%s fps  (%g Hz)" % (rate, round(RATES[rate] / 1000.0, 1)) for rate in rates])
    return rates[chosen] if chosen >= 0 else None


def pattern_file(rate):
    return os.path.join(MEDIA, "crosstalk-%s.3D.SBS.mkv" % rate)


def require_active_3d():
    """True when 3D on a VRR display is on and Hardware based is Kodi's preferred
    3D mode; otherwise says where to choose them (a pattern forced into the mode
    then breaks playback)."""
    if setting(FS3D_CONTROL_SETTING) is True and setting(MODE_SETTING) == HARDWARE:
        return True
    xbmcgui.Dialog().ok(NAME, "The test patterns need Settings > System > Yacer > Video > 3D on a "
                        "VRR display, and Settings > System > Display > Stereoscopic 3D > "
                        "Preferred mode: Hardware based. It is offered when the TV reports game "
                        "VRR at 120 Hz or more and no HDMI 3D.")
    return False


def play_pattern(pattern):
    """The test pattern in frame-sequential 3D, the mode chosen as if by hand
    before it starts, so Kodi does not ask. A film already playing is stopped
    first, if the viewer agrees."""
    player = Stops()
    if player.isPlaying():
        if not xbmcgui.Dialog().yesno(NAME, "Stop what is playing and play the test pattern?"):
            return False
        # Kodi forgets a chosen 3D mode when it handles the stop, which comes
        # after the player has closed: wait for it, not for the player
        player.stop()
        wait_until(player.stopped.is_set)
    rpc("GUI.SetStereoscopicMode", mode=HARDWARE_NAME)
    player.play(pattern)
    if wait_until(lambda: playing_pattern(player, pattern)):
        return True
    if xbmc.Monitor().abortRequested():
        return False
    xbmcgui.Dialog().notification(NAME, "The test pattern did not start",
                                  xbmcgui.NOTIFICATION_ERROR, 5000)
    return False


class Stops(xbmc.Player):
    """A player that sees playback stop (called back while this thread waits
    in waitForAbort)."""

    def __init__(self):
        super().__init__()
        self.stopped = threading.Event()

    def onPlayBackStopped(self):
        self.stopped.set()

    def onPlayBackEnded(self):
        self.stopped.set()


def playing_pattern(player, pattern):
    try:
        return player.isPlayingVideo() and player.getPlayingFile() == pattern
    except RuntimeError:                         # it stopped in between
        return False


def redraw_auto_us():
    """The automatic redraw time of the 3D base being sent, else the one the
    service kept from the last 3D film."""
    base = core.picture_now_us(core.parse_fs3d_state(core.read_sysfs(core.FS3D_STATE)),
                               core.parse_vinfo(core.read_sysfs(core.DISPLAY_VINFO)))
    return ADDON.getSettingInt("lens_redraw_auto_us") if base is None else base


def setting(setting_id):
    """A Kodi setting's value, or None."""
    return (rpc("Settings.GetSettingValue", setting=setting_id) or {}).get("value")


def delay_in_use(state):
    """The 3D glasses delay in use (where a rate not tuned yet starts)."""
    value = state.get("delay")
    return value if isinstance(value, int) else 0


def edit_delays():
    """Settings -> 3D glasses delay: the delay of each film rate, set by hand.
    The service keeps them and applies one at once if 3D plays at its rate."""
    state = read_state()
    delays = dict(state.get("delays") or {})
    start = delay_in_use(state)
    dialog = xbmcgui.Dialog()
    while True:
        rates = list(RATES)
        items = ["%s fps:  %d µs" % (r, delays[r]) if r in delays
                 else "%s fps:  not set yet (starts at %d µs)" % (r, start) for r in rates]
        chosen = dialog.select("3D glasses delay by film rate", items)
        if chosen < 0:
            return
        rate = rates[chosen]
        text = dialog.input("3D glasses delay at %s fps, in µs (%d to %d)"
                            % (rate, core.DELAY_MIN_US, core.DELAY_MAX_US),
                            defaultt=str(delays.get(rate, start)))
        if not text:
            continue
        try:
            us = core.clamp_delay(int(text.strip()))
        except ValueError:
            dialog.notification(NAME, "Not a number: %s" % text, xbmcgui.NOTIFICATION_WARNING, 3000)
            continue
        delays[rate] = us
        tell_service(core.delay_message(rate, us))


class Slider(xbmcgui.WindowXMLDialog):
    """One value the service keeps, on a slider: each step is applied at once.
    Back or OK closes it, and so does a second without a key, as Kodi's own
    slider popup."""
    HEADING, SLIDER, VALUE = 10, 11, 12
    IDLE_S = 1.0
    # heading, range, step, label
    KINDS = {
        "delay": ("3D glasses delay", core.DELAY_MIN_US, core.DELAY_MAX_US, core.DELAY_STEP_US,
                  core.delay_label),
        "depth": ("3D depth", -core.DEPTH_MAX, core.DEPTH_MAX, 1, core.depth_label),
        "subtitledepth": ("3D subtitle depth", -core.DEPTH_MAX, core.DEPTH_MAX, 1,
                          core.depth_label),
    }

    def __init__(self, *args, **kwargs):
        self.what = kwargs["what"]
        self.heading, self.lo, self.hi, self.step, self.label = self.KINDS[self.what]
        state = read_state()
        value = state.get(self.what)
        self.value = value if isinstance(value, int) else 0
        self.last_key = time.monotonic()
        self.open = False

    def onInit(self):
        self.open = True
        self.getControl(self.HEADING).setLabel(self.heading)
        slider = self.getControl(self.SLIDER)
        slider.setInt(self.value, self.lo, self.step, self.hi)
        self.getControl(self.VALUE).setLabel(self.label(self.value))
        self.setFocusId(self.SLIDER)
        threading.Thread(target=self.idle, daemon=True).start()

    def idle(self):
        monitor = xbmc.Monitor()
        while self.open and not monitor.waitForAbort(0.1):
            if time.monotonic() - self.last_key >= self.IDLE_S:
                self.finish()

    def onAction(self, action):
        self.last_key = time.monotonic()
        action_id = action.getId()
        if action_id in BACK + (xbmcgui.ACTION_SELECT_ITEM,):
            self.finish()
        elif action_id in (xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT):
            self.changed()

    def onClick(self, control):
        self.last_key = time.monotonic()
        self.changed()

    def changed(self):
        """The slider control has stepped itself: the service applies its value."""
        value = max(self.lo, min(self.hi, self.getControl(self.SLIDER).getInt()))
        if value == self.value:
            return
        self.value = value
        self.getControl(self.VALUE).setLabel(self.label(value))
        tell_service(core.set_message(self.what, value))

    def finish(self):
        if self.open:
            self.open = False
            self.close()


def slider(what):
    if what not in Slider.KINDS:
        return
    window = Slider("script-shutter3d-slider.xml", ADDON.getAddonInfo("path"), "Default", "1080i",
                    what=what)
    window.doModal()
    del window


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "delay":
        edit_delays()
        return
    if len(sys.argv) > 2 and sys.argv[1] == "slider":
        slider(sys.argv[2])
        return
    while True:
        window = Main("script-shutter3d-main.xml", ADDON.getAddonInfo("path"), "Default", "1080i")
        window.doModal()
        chosen = window.next
        del window
        if chosen == "settings":
            ADDON.openSettings()                 # the service rereads them itself
        elif chosen == "pattern":
            if not require_active_3d():
                continue
            rate = pick_rate("Test pattern at which film rate?")
            if rate and play_pattern(pattern_file(rate)):
                tune(rate)
                return
        else:
            return


if __name__ == "__main__":
    main()

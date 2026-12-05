"""Programs -> Active 3D for VRR displays: one window that looks and behaves as
Virtual Sound's does. Sections down the left for what 3D is doing, the glasses,
crosstalk (a page of delays, one of lens timing), the picture and the rest; settings are rows changed on the
screen (OK, then Left/Right; Menu: every value, or reset), the focused row's
help on the right, choices in Kodi's select dialog. The window stays up; the service owns
the emitter and does what the buttons ask. The eye switch delay is the 3D
glasses delay the service keeps for each film rate, set on the Crosstalk page
and over the test pattern.

RunScript(service.shutter3d.allolive,slider,<depth|subtitledepth>) opens the
slider the skin's depth buttons show while 3D plays; RunScript(...,delay) the
delay of each film rate."""

import os
import re
import sys
import threading
import time
import traceback
from functools import partial

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "resources", "lib"))

import xbmc  # noqa: E402
import xbmcaddon  # noqa: E402
import xbmcgui  # noqa: E402
import xbmcvfs  # noqa: E402

from shutter3d import core, dialogs, screen  # noqa: E402
from shutter3d.ids import (ADDON, BOOST_KEPT_FILE, FS3D_CONTROL_SETTING, read_state, rpc,  # noqa: E402
                           tell_service)
from shutter3d.status import DELAYS, PAIRING, TEST, summary  # noqa: E402

NAME = ADDON.getAddonInfo("name")
MEDIA = os.path.join(ADDON.getAddonInfo("path"), "resources", "media")
# film rate -> the refresh the box shows it at in 3D, in mHz; a test pattern for
# each, crosstalk-<rate>.3D.SBS.mkv
RATES = {core.rate_name(fps): core.display_mhz(fps) for fps in core.FILM_RATES}
# every rate a delay is set for
DELAY_RATES = tuple(map(core.rate_name, core.FILM_RATES + core.OTHER_RATES))
# Kodi's preferred 3D mode, and its Hardware based mode in it and in GUI.SetStereoscopicMode:
# frame-sequential 3D on a VRR display while the yacer control is on
MODE_SETTING, HARDWARE, HARDWARE_NAME = "videoscreen.preferedstereoscopicmode", 8, "hardware_based"
BACK = (xbmcgui.ACTION_PARENT_DIR, xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK)
LEFT, RIGHT = xbmcgui.ACTION_MOVE_LEFT, xbmcgui.ACTION_MOVE_RIGHT
UP, DOWN = xbmcgui.ACTION_MOVE_UP, xbmcgui.ACTION_MOVE_DOWN
# the Info key too: a remote's Menu button may send it
CONTEXT = (getattr(xbmcgui, "ACTION_CONTEXT_MENU", 117), getattr(xbmcgui, "ACTION_MENU", 163),
           getattr(xbmcgui, "ACTION_SHOW_INFO", 11))


class Main(xbmcgui.WindowXMLDialog):
    """Sections on the left, each section's page beside them, the focused row's help on the right."""
    SECTIONS_LIST = 9000
    # page, string of its name, icon
    SECTIONS = (("home", 30070, "nav-3d.png"), ("glasses", 30010, "nav-glasses.png"),
                ("crosstalk", 30077, "nav-crosstalk.png"), ("picture", 30071, "nav-picture.png"), ("settings", 30072, "nav-settings.png"))
    # a page opened from another page's row: the page and that row
    PARENTS = {"boost": ("picture", 322), "delay": ("crosstalk", 410), "timing": ("crosstalk", 411)}
    SUBTITLE, STATUS, FOOTER, HELP, TITLE = 28, 29, 95, 96, 97
    CARD_STATUS, STATUS_TITLE, STATUS_TEXT, STATUS_ACTION = 100, 102, 103, 104
    CARD_GLASSES, CARD_PICTURE, GLASSES_TEXT, PICTURE_TEXT = 130, 131, 133, 134
    EMITTER_TITLE, EMITTER_TEXT = 110, 111
    EMITTER, PAIR = 200, 202
    SDR, TRANSMISSION, RED, GREEN, BLUE = 300, 310, 311, 312, 313
    BOOST, HOW = 320, 322
    CLOSED, REDRAW, ADJUST, TIMING_VESA, TEST, OPEN_TIME = 401, 402, 403, 404, 405, 406
    GLASSES_TEST = 204
    DELAYS_PAGE, TIMING_PAGE = 410, 411
    PAUSE, VERSION, FIRMWARE = 500, 501, 502
    DELAY_ROWS = (600, 601, 602, 603, 604, 605, 606, 607)       # as DELAY_RATES
    TESTS = (TEST, GLASSES_TEST)
    BOOST_ROWS = (700, 701, 702, 703, 704, 705, 706, 707)     # as screen.BOOST_ROWS
    PAGES = {"home": (100, 130, 131), "glasses": (204, 202, 200),
             "crosstalk": (410, 411, 405), "delay": DELAY_ROWS, "timing": (401, 402, 403, 406, 404),
             "picture": (320, 300, 310, 311, 312, 313, 322), "boost": BOOST_ROWS,
             "settings": (500, 501, 502)}
    BOOLS = ("boost_enabled", "sdr_as_hdr", "lens_closed")
    # value row: its setting, its label's string
    NUMBERS = {TRANSMISSION: ("lens_transmission", 30055), RED: ("lens_red", 30051),
               GREEN: ("lens_green", 30052), BLUE: ("lens_blue", 30053),
               ADJUST: ("lens_redraw_adjust_us", 30032), PAUSE: ("start_pause", 30015)}
    TOGGLES = {BOOST: ("boost_enabled", 30073), SDR: ("sdr_as_hdr", 30058), CLOSED: ("lens_closed", 30021)}
    # rows that only say something: greyed, focused for their help, nothing to change
    FACTS = (EMITTER, REDRAW, TIMING_VESA, OPEN_TIME, VERSION, FIRMWARE) + BOOST_ROWS
    FACT_HELPS = {EMITTER: screen.EMITTER_HELP, REDRAW: screen.REDRAW_HELP, TIMING_VESA: screen.VESA_FIXED,
                  VERSION: screen.VERSION_HELP,
                  FIRMWARE: screen.FIRMWARE_HELP}
    HELPS = {BOOST: 30074, TRANSMISSION: 30056, RED: 30054, GREEN: 30054, BLUE: 30054, SDR: 30059,
             CLOSED: 30022, ADJUST: 30028, PAUSE: 30016}
    TEXTBOXES = (HELP, STATUS_TEXT, GLASSES_TEXT, PICTURE_TEXT, EMITTER_TEXT)
    WINDOW = "Window.IsActive(script-shutter3d-main.xml)"

    def __init__(self, *args, **kwargs):
        self.start = kwargs.get("page") or "home"
        self.page = ""                       # the page shown, none before onInit
        self.next = None
        self.open = False
        self.busy = False                    # a key's flow (a dialog over the window) still running
        # edit mode: None off, else the focused row; on until OK or Back, over Up and Down
        self.editing = None
        self.texts = {}                      # what each control shows, sent only on change
        self.state = {}
        self.about = ""
        self.listed = []                     # the sections in the side list
        self.blocked = {}                    # rows that cannot be changed now -> why
        self.sent = {}                       # film rate -> (delay, until): shown before the service says it
        self.drawing = threading.RLock()     # the follow thread's redraw and a key's: one at a time

    def onInit(self):
        if self.open:                        # back from a dialog over the window
            self.refresh()
            return
        self.open = True
        self.texts = {}                      # the controls start from the window's XML
        self.page = ""
        self.listed = []
        self.goto(self.start)
        threading.Thread(target=self.follow, daemon=True).start()

    # what is shown, sent only on change

    def put(self, control, value):
        if self.texts.get(control) != value:
            self.texts[control] = value
            if control in self.TEXTBOXES:
                self.getControl(control).setText(value)
            else:
                self.getControl(control).setLabel(value)

    def row(self, control, label, value=""):
        shown = (label, value, self.fixed(control))
        if self.texts.get(control) != shown:
            self.texts[control] = shown
            if self.fixed(control):
                label, value = screen.grey(label), screen.grey(value)
            self.getControl(control).setLabel(label, label2=value)

    def fixed(self, control):
        """A row that only says something, or cannot be changed now."""
        return control in self.FACTS or control in self.blocked

    def value_row(self, control, label, value):
        changing = control == self.editing and self.editable(control)
        self.row(control, label, screen.being_changed(value) if changing else value)

    def editable(self, control):
        """A row whose value Left and Right change in edit mode."""
        values = tuple(self.NUMBERS) + tuple(self.TOGGLES) + self.DELAY_ROWS
        return control in values and not self.fixed(control)

    def prop(self, name, value):
        if self.texts.get(("prop", name)) != value:
            self.texts[("prop", name)] = value
            self.setProperty(name, value)

    def visible(self, control, on):
        if self.texts.get(("visible", control)) != on:
            self.texts[("visible", control)] = on
            self.getControl(control).setVisible(on)

    def shown(self, control):
        return self.texts.get(("visible", control)) is not False

    # pages

    def list_sections(self, board):
        """The side list for the emitter connected: a VESA board has nothing under Picture."""
        listed = [section for section in self.SECTIONS if not (board and section[0] == "picture")]
        if listed == self.listed:
            return
        self.listed = listed
        sections = self.getControl(self.SECTIONS_LIST)
        sections.reset()
        for _, name, icon in listed:
            item = xbmcgui.ListItem(ADDON.getLocalizedString(name))
            item.setArt({"icon": icon})
            sections.addItem(item)
        if self.page:
            sections.selectItem(self.side_of(self.page))

    def side_of(self, page):
        page = self.PARENTS.get(page, (page,))[0]
        return [name for name, _, _ in self.listed].index(page)

    def side_page(self):
        position = self.getControl(self.SECTIONS_LIST).getSelectedPosition()
        return self.listed[min(len(self.listed) - 1, max(0, position))][0]

    def switch_to(self, page):
        if page == self.page:
            return
        self.editing = None
        self.page = page
        self.prop("page", page)
        self.refresh()

    def goto(self, page, focus=None):
        """Shows a page, selecting its section in the list, and moves into it."""
        self.switch_to(page)
        sections = self.getControl(self.SECTIONS_LIST)
        if sections.getSelectedPosition() != self.side_of(page):
            sections.selectItem(self.side_of(page))
        self.enter(focus)

    def enter(self, focus=None):
        """Into the page: `focus`, else its first row that can be changed, else its first."""
        rows = [c for c in self.PAGES[self.page] if self.shown(c)]
        first = next((c for c in rows if not self.fixed(c)), next(iter(rows), self.SECTIONS_LIST))
        target = focus if focus in rows else first
        self.setFocusId(target)
        self.describe(target)

    # reading

    def read(self, settings, name):
        if name == "start_pause":
            return settings.getSettingNumber(name)
        if name in self.BOOLS:
            return settings.getSettingBool(name)
        return settings.getSettingInt(name)

    def write(self, name, value):
        settings = xbmcaddon.Addon()
        if name == "start_pause":
            settings.setSettingNumber(name, value)
        elif name in self.BOOLS:
            settings.setSettingBool(name, value)
        else:
            settings.setSettingInt(name, value)
        tell_service("lens")                     # the service rereads them at once
        self.refresh()

    def lens_timing(self, settings):
        """(lenses closed on redraw, adjustment, redraw time) as the open time is estimated from."""
        return (self.read(settings, "lens_closed"), self.read(settings, "lens_redraw_adjust_us"),
                redraw_auto_us())

    def delays(self):
        """The delay of each film rate, one just sent from here before the service says it."""
        delays = dict(self.state.get("delays") or {})
        for rate, (us, until) in list(self.sent.items()):
            if delays.get(rate) == us or time.monotonic() > until:
                del self.sent[rate]
            else:
                delays[rate] = us
        return delays

    def refresh(self):
        with self.drawing:
            self._refresh()
            if self.open:
                self.describe()

    def _refresh(self):
        self.state = read_state()
        settings = xbmcaddon.Addon()             # as saved now, whoever saved it
        text = ADDON.getLocalizedString
        kind = self.state.get("kind", "")
        board = kind == "board"
        gone = board and self.page in ("picture", "boost")
        if gone:                                 # a VESA board came while its page was up
            self.page, self.editing = "home", None
            self.prop("page", self.page)
        self.list_sections(board)
        colour, title, self.about = summary(self.state)
        emitter = {"pi": "Pi", "board": "VESA"}.get(kind)
        self.put(self.SUBTITLE, "3D glasses - version %s" % ADDON.getAddonInfo("version"))
        self.put(self.STATUS, "[COLOR %s]●[/COLOR]  %s%s" % (colour, title, " · " + emitter if emitter else ""))
        self.put(self.TITLE, screen.TITLES.get(self.page, ""))
        colours = [self.read(settings, "lens_" + name) for name in ("red", "green", "blue")]
        closed = self.read(settings, "lens_closed")
        sdr = self.read(settings, "sdr_as_hdr")
        transmission = self.read(settings, "lens_transmission")
        delays = self.delays()
        taken, boost = core.boost_taken(), self.read(settings, "boost_enabled")
        why = screen.boost_blocked(taken, boost)
        self.blocked = {control: why[name] for control, (name, _) in list(self.NUMBERS.items())
                        + list(self.TOGGLES.items()) if name in why}
        blocked_test = screen.test_blocked(self.state)
        if blocked_test:
            self.blocked.update((control, blocked_test) for control in self.TESTS)
        # the first section
        dot, card_title, line, does = screen.status_card(self.state)
        self.prop("dot", dot)
        self.prop("vesa", "true" if board else "")
        self.put(self.STATUS_TITLE, card_title)
        self.put(self.STATUS_TEXT, line)
        self.put(self.STATUS_ACTION, screen.marked(does, screen.ACTION) if does else "")
        self.put(self.GLASSES_TEXT, screen.glasses_card(kind))
        self.put(self.PICTURE_TEXT, screen.picture_card(
            sdr, transmission, colours, boost if taken else None))
        emitter_title, emitter_text = screen.emitter_card(self.state)
        self.put(self.EMITTER_TITLE, emitter_title)
        self.put(self.EMITTER_TEXT, emitter_text)
        # glasses
        self.row(self.EMITTER, "Emitter", {"pi": "Pi", "board": "VESA board"}.get(kind, "none found"))
        self.row(self.PAIR, "Pairing the glasses", screen.ACTION)
        for control in self.TESTS:
            self.row(control, "Test glasses", screen.ACTION)
        # crosstalk: its two pages' rows, then what is on them
        self.row(self.DELAYS_PAGE, screen.TITLES["delay"], screen.marked("per frame rate", screen.PAGE))
        self.row(self.TIMING_PAGE, screen.TITLES["timing"],
                 screen.marked(screen.timing_summary(board, closed), screen.PAGE))
        for control, rate in zip(self.DELAY_ROWS, DELAY_RATES, strict=True):
            self.value_row(control, "%s fps" % rate, screen.delay_value(delays, rate))
        self.row(self.REDRAW, "Automatic redraw time", "%d µs" % redraw_auto_us())
        self.row(self.TIMING_VESA, "VESA emitter", "its own timing")
        # settings' rows
        for control, (name, string) in self.NUMBERS.items():
            self.value_row(control, text(string).replace(" (%)", "").replace(" (seconds)", ""),
                           screen.value_text(name, self.read(settings, name)))
        for control, (name, string) in self.TOGGLES.items():
            self.value_row(control, text(string), "On" if self.read(settings, name) else "Off")
        # the boost, in Kodi's numbers
        status = boost_status() if taken else None
        used = screen.boost_values(status, taken)
        self.row(self.OPEN_TIME, "Lens open time per eye", screen.open_time(*self.lens_timing(settings)))
        self.row(self.HOW, screen.HOW_TITLE, screen.marked(used[4] if status else "", screen.PAGE))
        for control, (_, label, _help), value in zip(self.BOOST_ROWS, screen.BOOST_ROWS, used, strict=True):
            self.row(control, label, value)
        # settings and maintenance
        self.row(self.VERSION, "Add-on version", ADDON.getAddonInfo("version"))
        self.row(self.FIRMWARE, "Pi firmware", self.state.get("build") or "unknown")
        self.visible(self.FIRMWARE, kind == "pi")
        # rows that do not apply are hidden
        for control in (self.CARD_PICTURE, self.BOOST, self.SDR, self.TRANSMISSION, self.RED,
                        self.GREEN, self.BLUE, self.HOW, self.CLOSED):
            self.visible(control, not board)
        for control in (self.REDRAW, self.ADJUST):
            self.visible(control, not board and closed)
        self.visible(self.OPEN_TIME, not board)
        self.visible(self.TIMING_VESA, board)
        if self.editing is not None and not self.shown(self.editing):
            self.editing = None
        focus = self.getFocusId()
        if gone and focus != self.SECTIONS_LIST or focus in self.PAGES.get(self.page, ()) and not self.shown(focus):
            self.enter()                         # the focused row went: never nothing focused

    # help and key hints

    def help_of(self, control):
        text = self.own_help(control)
        if control in self.blocked:
            return "%s\n\nCannot be changed now. %s" % (text, self.blocked[control])
        return text

    def own_help(self, control):
        if control == self.HOW:
            return screen.HOW if core.boost_taken() else "%s\n\n%s" % (screen.HOW, screen.NO_SWITCH)
        if control in self.BOOST_ROWS:
            return screen.BOOST_ROWS[self.BOOST_ROWS.index(control)][2]
        if control in self.HELPS:
            text = ADDON.getLocalizedString(self.HELPS[control])
            return text if control != self.ADJUST else "%s\n\nCurrent redraw time: %d µs." % (
                text, redraw_auto_us() + self.read(xbmcaddon.Addon(), "lens_redraw_adjust_us"))
        if control == self.OPEN_TIME:
            return screen.open_help(*self.lens_timing(xbmcaddon.Addon()))
        if control in self.FACT_HELPS:
            return self.FACT_HELPS[control]
        if control == self.CARD_STATUS:
            return screen.test_blocked(self.state) or TEST
        if control in self.TESTS:
            return TEST
        if control in (self.CARD_GLASSES, self.PAIR):
            return PAIRING
        if control == self.CARD_PICTURE:
            return screen.PICTURE_HELP
        if control == self.DELAYS_PAGE:
            return DELAYS
        if control == self.TIMING_PAGE:
            return screen.TIMING_HELP
        if control in self.DELAY_ROWS:
            return "%s\n\nMenu: type a value." % DELAYS
        return ""

    def menu_items(self, control):
        """What Menu offers on a row that is not On/Off."""
        name = self.NUMBERS[control][0] if control in self.NUMBERS and control not in self.blocked else None
        return screen.menu_items(name, self.read(xbmcaddon.Addon(), name) if name else None,
                                 typed=control in self.DELAY_ROWS, help_text=self.help_of(control),
                                 panel=self.page != "home")      # the first section has no help panel

    def menu_word(self, control):
        if control in self.TOGGLES and control not in self.blocked:
            return "all values"
        return screen.menu_word(self.menu_items(control))

    def describe(self, focus=None):
        """The key hints and the right panel's help for the control in focus."""
        focus = focus if focus is not None else self.getFocusId()
        parent = self.PARENTS.get(self.page)
        back = ADDON.getLocalizedString(dict((p, s) for p, s, _ in self.SECTIONS)[parent[0]]) \
            if parent else "sections"
        if focus == self.SECTIONS_LIST or focus not in self.PAGES.get(self.page, ()):
            self.put(self.FOOTER, screen.hint("sidebar"))
            rows = [c for c in self.PAGES.get(self.page, ()) if self.shown(c)]       # the first row's help
            focus = next((c for c in rows if not self.fixed(c)), rows[0] if rows else None)
        else:
            values = tuple(self.NUMBERS) + tuple(self.TOGGLES) + self.DELAY_ROWS
            kind = "value" if focus in values else \
                "page" if focus in (self.HOW, self.DELAYS_PAGE, self.TIMING_PAGE, self.CARD_GLASSES,
                                    self.CARD_PICTURE) else "action"
            verb = None
            if self.fixed(focus) or focus == self.CARD_STATUS and screen.test_blocked(self.state):
                kind = "fixed"
            elif focus == self.CARD_STATUS or focus in self.TESTS:
                verb = "choose a frame rate"
            elif focus == self.PAIR:
                verb = "show it"
            mode = self.editing is not None
            self.put(self.FOOTER, screen.hint(kind, editing=mode and self.editable(focus), verb=verb,
                                              menu=None if mode else self.menu_word(focus),
                                              back="done" if mode else back))
        self.put(self.HELP, self.help_of(focus) if focus is not None else "")

    def follow(self):
        """The board comes and goes and 3D starts while the window is up. Closes when the
        window is gone, and when the add-on was updated under it (its code stays the old one)."""
        monitor, gone, said = xbmc.Monitor(), 0, None
        started = installed_version()
        while self.open and not monitor.waitForAbort(1):
            gone = 0 if xbmc.getCondVisibility(self.WINDOW) else gone + 1
            if gone >= 3:
                self.close()
            elif started and installed_version() not in (started, None):
                self.close()
                xbmcgui.Dialog().notification(NAME, "The add-on was updated. Please open it again.")
            elif self.open:
                try:
                    self.refresh()
                except Exception:                # noqa: BLE001 - the window stays alive whatever one refresh met
                    met = traceback.format_exc()
                    if met != said:
                        xbmc.log("shutter3d screen: %s" % met, xbmc.LOGERROR)
                    said = met

    # input

    def onFocus(self, control):
        if not self.open:
            return
        if self.editing is not None and control != self.editing:
            # Up/Down: edit mode goes along; out of the page's rows it ends
            self.edit(control if control in self.PAGES.get(self.page, ()) else None)
        self.describe(control)

    def flow(self, handle, *args):
        """One key's flow at a time: a key pressed between two dialogs is left alone."""
        if self.busy:
            return
        self.busy = True
        try:
            handle(*args)
        finally:
            self.busy = False

    def onAction(self, action):
        self.flow(self.action, action.getId())

    def onClick(self, control):
        self.flow(self.click, control)

    def edit(self, control):
        """`control` the row being changed (None: none), its value between ‹ ›."""
        self.editing = control
        self.refresh()

    def action(self, action_id):
        focus = self.getFocusId()
        if action_id == xbmcgui.ACTION_STOP:
            self.close()
        elif action_id in BACK:
            if self.editing is not None:
                self.edit(None)
            elif self.page in self.PARENTS:
                self.goto(*self.PARENTS[self.page])
            elif focus != self.SECTIONS_LIST and focus:
                self.setFocusId(self.SECTIONS_LIST)
                self.describe(self.SECTIONS_LIST)
            else:
                self.close()
        elif action_id in CONTEXT:
            if focus != self.SECTIONS_LIST:
                self.context(focus)
        elif action_id in (LEFT, RIGHT):
            if focus == self.SECTIONS_LIST:
                if action_id == RIGHT:
                    self.enter()
            elif self.editing is not None:
                if self.editable(focus):         # a read-only row: nothing, the mode stays
                    self.editing = focus
                    self.step(focus, -1 if action_id == LEFT else 1)
            elif action_id == LEFT:
                self.setFocusId(self.SECTIONS_LIST)
                self.describe(self.SECTIONS_LIST)
        elif action_id in (UP, DOWN) and focus == self.SECTIONS_LIST:
            self.switch_to(self.side_page())
            self.describe(focus)
        else:
            self.describe()

    def click(self, control):
        if control == self.SECTIONS_LIST:
            self.switch_to(self.side_page())
            self.enter()
        elif self.editing is not None and not self.editable(control):
            self.edit(None)                      # OK on a row with nothing to change: done
            if not self.fixed(control):
                self.click(control)
        elif control in self.blocked:
            return
        elif control in self.NUMBERS or control in self.TOGGLES or control in self.DELAY_ROWS:
            self.edit(None if self.editing == control else control)
        elif control in (self.CARD_STATUS,) + self.TESTS and not screen.test_blocked(self.state):
            self.next = "pattern"
            self.close()
        elif control == self.CARD_GLASSES:
            self.goto("glasses")
        elif control == self.CARD_PICTURE:
            self.goto("picture")
        elif control == self.HOW:
            self.goto("boost")
        elif control == self.DELAYS_PAGE:
            self.goto("delay")
        elif control == self.TIMING_PAGE:
            self.goto("timing")
        elif control == self.PAIR:
            dialogs.show("Pairing the glasses", PAIRING)

    def step(self, control, step):
        if control in self.DELAY_ROWS:
            rate = DELAY_RATES[self.DELAY_ROWS.index(control)]
            now = self.delays().get(rate)
            if now is not None:
                self.set_delay(rate, now + step * core.DELAY_STEP_US)
        elif control in self.TOGGLES:
            name = self.TOGGLES[control][0]
            self.write(name, not self.read(xbmcaddon.Addon(), name))
        else:
            name = self.NUMBERS[control][0]
            self.write(name, screen.stepped(name, self.read(xbmcaddon.Addon(), name), step))

    def set_delay(self, rate, us):
        us = core.clamp_delay(us)
        self.sent[rate] = (us, time.monotonic() + 3.0)
        tell_service(core.delay_message(rate, us))       # the service keeps and applies it
        self.refresh()

    def context(self, control):
        """Menu on a row: an On/Off row's every value; else what menu_items has, a single help or
        typed value at once."""
        if control in self.TOGGLES and control not in self.blocked:
            name, string = self.TOGGLES[control]
            now = int(self.read(xbmcaddon.Addon(), name))
            chosen = dialogs.pick(ADDON.getLocalizedString(string),
                                  list(zip(("Off", "On"), screen.CHOICES[name], strict=True)), now)
            if chosen is not None and chosen != now:
                self.write(name, bool(chosen))
            return
        items = self.menu_items(control)
        if not items:
            return
        title = self.texts.get(control)
        title = title[0] if isinstance(title, tuple) else NAME
        labels, actions = [], []
        for item in items:
            if item == "reset":
                name = self.NUMBERS[control][0]
                labels.append("Reset to default (%s)" % screen.value_text(name, screen.DEFAULTS[name]))
                actions.append(partial(self.reset, name))
            elif item == "type":
                rate = DELAY_RATES[self.DELAY_ROWS.index(control)]
                labels.append("Type a value…")
                actions.append(partial(self.type_delay, rate))
            else:
                labels.append("Help")
                actions.append(partial(dialogs.show, title, self.help_of(control)))
        if len(items) == 1 and items[0] != "reset":
            chosen = 0
        else:
            chosen = xbmcgui.Dialog().contextmenu(labels)
        if 0 <= chosen < len(actions):
            actions[chosen]()
        self.refresh()

    def reset(self, name):
        self.editing = None
        self.write(name, screen.DEFAULTS[name])

    def type_delay(self, rate):
        now = self.delays().get(rate, 0)
        text = xbmcgui.Dialog().input("3D glasses delay at %s fps, in µs (%d to %d)"
                                      % (rate, core.DELAY_MIN_US, core.DELAY_MAX_US), defaultt=str(now))
        if not text:
            return
        try:
            us = int(text.strip())
        except ValueError:
            dialogs.show(NAME, "Not a number: %s" % text, "warn")
            return
        self.editing = None
        self.set_delay(rate, us)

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
    HELP_IDS = {DELAY: 30031, CLOSED: 30022, REDRAW: 30028}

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
        self.getControl(self.TITLE).setLabel("Test glasses  -  %s fps" % self.rate)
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
                 screen.being_changed("%d µs" % (self.delay() if delay is None else delay)))
        self.row(self.BOARD_INFO, screen.grey(ADDON.getLocalizedString(30029)))
        self.row(self.CLOSED, ADDON.getLocalizedString(30021), screen.being_changed("On" if closed else "Off"))
        self.row(self.REDRAW, ADDON.getLocalizedString(30032), screen.being_changed("%d µs %s %d µs" % (
            redraw_auto_us(), "-" if adjust < 0 else "+", abs(adjust))))
        for control, visible in ((self.BOARD_INFO, not pi), (self.CLOSED, pi), (self.REDRAW, pi and closed)):
            if self.texts.get(("visible", control)) != visible:
                self.texts[("visible", control)] = visible
                self.getControl(control).setVisible(visible)
        focused = self.getFocusId()
        fixed = focused == self.BOARD_INFO
        self.getControl(95).setLabel("%s    Back: end the test" % ("Cannot be changed" if fixed else "Left/Right: change"))
        if focused != self.focused and (fixed or focused in self.HELP_IDS):
            self.focused = focused
            self.getControl(self.HELP).setText(
                screen.VESA_TUNE if fixed else ADDON.getLocalizedString(self.HELP_IDS[focused]))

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
        """The delay kept for the pattern's rate (the emitter's until the service says it)."""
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
    """The film rate the viewer picks in the add-on's picker, or None."""
    state = read_state()
    delays = state.get("delays") or {}
    rates = list(RATES)
    chosen = dialogs.pick(heading, [
        ("%s fps" % rate, "%g Hz on screen · glasses delay %s" % (
            round(RATES[rate] / 1000.0, 1), screen.delay_value(delays, rate))) for rate in rates])
    return None if chosen is None else rates[chosen]


def pattern_file(rate):
    return os.path.join(MEDIA, "crosstalk-%s.3D.SBS.mkv" % rate)


def require_active_3d():
    """True when 3D on a VRR display is on and Hardware based is Kodi's preferred
    3D mode; otherwise says where to choose them (a pattern forced into the mode
    then breaks playback)."""
    if setting(FS3D_CONTROL_SETTING) is True and setting(MODE_SETTING) == HARDWARE:
        return True
    dialogs.show(NAME, "The test pattern needs two settings.\n\n"
 "1. Settings > System > Yacer > Video > 3D on a VRR display\n"
 "2. Settings > System > Display > Stereoscopic 3D > Preferred mode: Hardware based\n\n"
 "The first one appears when the TV supports VRR at 120 Hz or higher and has no HDMI 3D.")
    return False


def play_pattern(pattern):
    """The test pattern in frame-sequential 3D, the mode chosen as if by hand
    before it starts, so Kodi does not ask. A film already playing is stopped
    first, if the viewer agrees."""
    player = Stops()
    if player.isPlaying():
        if not dialogs.ask(NAME, "Stop playback and start the test pattern?", "Stop and play"):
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


def installed_version():
    """The version in the add-on's addon.xml on disk now, None if unreadable."""
    try:
        with open(os.path.join(ADDON.getAddonInfo("path"), "addon.xml"), encoding="utf-8") as f:
            found = re.search(r'<addon\b[^>]*\bversion="([^"]+)"', f.read())
    except OSError:
        return None
    return found.group(1) if found else None


def boost_status():
    """Kodi's numbers of the last boost: this run's, else those the service kept."""
    return (core.parse_boost_status(core.read_text(core.BOOST_STATUS_FILE))
            or core.parse_boost_status(core.read_text(xbmcvfs.translatePath(BOOST_KEPT_FILE))))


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
    """The delay the emitter has: the playing film rate's."""
    value = state.get("delay")
    return value if isinstance(value, int) else 0


class Slider(xbmcgui.WindowXMLDialog):
    """One value the service keeps, on a slider: each step is applied at once.
    Back or OK closes it, and so does a second without a key, as Kodi's own
    slider popup."""
    HEADING, SLIDER, VALUE = 10, 11, 12
    IDLE_S = 1.0
    # heading, range, step, label
    KINDS = {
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
    if len(sys.argv) > 2 and sys.argv[1] == "slider":
        slider(sys.argv[2])
        return
    # Settings -> 3D glasses delay: the screen, on the delay of each film rate
    page = "delay" if len(sys.argv) > 1 and sys.argv[1] == "delay" else "home"
    while True:
        window = Main("script-shutter3d-main.xml", ADDON.getAddonInfo("path"), "Default", "1080i",
                      page=page)
        window.doModal()
        chosen, page = window.next, window.page or page
        del window
        if chosen == "pattern":
            if not require_active_3d():
                continue
            rate = pick_rate("Choose a frame rate for the test")
            if rate and play_pattern(pattern_file(rate)):
                tune(rate)
                # back on the screen once the pattern has stopped, unless something else plays now
                if not wait_until(lambda: not xbmc.Player().isPlaying(), 5.0):
                    return
        else:
            return


if __name__ == "__main__":
    main()

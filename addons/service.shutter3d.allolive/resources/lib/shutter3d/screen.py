"""What the screen under Programs shows, how its values step and what its key
hints and Menu offer, worded and marked as Virtual Sound's screen is. No Kodi imports. The figures are only the ones the box and the add-on report."""

import textwrap

from . import core
from .status import ON, STANDBY, summary

# a row that opens a page, and one whose OK does something there and then
PAGE, ACTION = "\u203a", "\u25ba"
# what Menu's "Reset to default" puts back (as settings.xml)
DEFAULTS = {"start_pause": 0.0, "lens_transmission": 40, "lens_red": 100, "lens_green": 91,
            "lens_blue": 105, "lens_redraw_adjust_us": 0}
# an On/Off row's two choices, Off first: what each does
CHOICES = {
    "boost_enabled": ("No boost. SDR 3D films play in SDR; Dolby Vision keeps the lens tint.",
                      "Brighter picture. A lower lens transmission gives more."),
    "sdr_as_hdr": ("SDR 3D films play unchanged, with no boost and no tint.",
                   "SDR 3D films play in HDR, brighter. From the next film."),
    "lens_closed": ("The lenses stay open: brightest, with some ghosting.",
                    "The lenses close while the TV draws: no ghosting, but darker."),
}
VESA = "The VESA emitter controls its own lens timing. Brightness boost and lens tint are not available with it."
PICTURE_HELP = "Brightness and color settings for watching through the glasses."
HOW_TITLE = "How the boost is calculated"
# a page opened from another page: the title over its rows
TITLES = {"boost": HOW_TITLE, "delay": "3D glasses delay", "timing": "Lens timing"}
TIMING_HELP = "When the lenses open and close, to reduce ghosting."
HOW = ("The glasses block light: each lens is open only part of the time, and even an open lens dims "
       "the picture.\n\n"
       "Boost = 1 ÷ time a lens is open ÷ lens transmission.\n"
       "A lower lens transmission gives a brighter picture.\n\n"
       "It stops at the TV's limit: the full peak for Dolby Vision, 70 % of it for SDR.\n\n"
       "Press OK to see the numbers.")
NEWER = "needs a newer system"
LATER = "after a 3D film"
NO_SWITCH = "Needs a newer system version. This one always boosts."
FILMS = {"dv": "Dolby Vision", "sdr": "SDR"}
# the boost page's rows: the number's name, its label, its help
BOOST_ROWS = (
    ("film", "Last 3D film", "The type of the last 3D film that was boosted. The numbers below come "
     "from that film and are kept after a restart."),
    ("open", "Lens open time share", "How much of the time each lens is open. Each eye gets every other "
     "screen refresh, and its lens opens after the TV has drawn the picture."),
    ("transmission", "Lens transmission", "The light that passes through an open lens, as set on the "
     "Picture page."),
    ("calculated", "Calculated boost", "The boost that would fully replace the blocked light: "
     "1 ÷ lens open time share ÷ lens transmission."),
    ("used", "Applied boost", "The boost actually used. For SDR films it can be lower than calculated, "
     "because of the brightness limit."),
    ("peak", "TV peak brightness", "The maximum brightness the TV reports."),
    ("limit", "Brightness limit", "Dolby Vision can use the TV's full peak, with highlights softened. "
     "SDR films in HDR stay at or below 70 % of it."),
    ("white", "SDR white", "How bright white is sent to the TV for SDR films: 100 nits times the applied "
     "boost. Through the glasses you see less."),
)


OPEN_HELP = ("Estimated from the lens timing above: how long each lens stays open per screen refresh. "
             "It depends on the film's frame rate.\n\nRead only.")


def open_time(closed, adjust_us, picture):
    """The lens open time estimated for a 23.976 fps film, as its row says it."""
    return "about %d µs (estimated)" % core.open_estimate_us(core.FILM_RATES[0], closed, adjust_us, picture)


def open_help(closed, adjust_us, picture):
    """The lens open time row's help: the estimate at each film rate."""
    rates = "\n".join("%s fps: %d µs" % (core.rate_name(fps), core.open_estimate_us(fps, closed, adjust_us, picture))
                      for fps in core.FILM_RATES)
    return "%s\n\n%s" % (OPEN_HELP, rates)


def boost_blocked(taken, on):
    """setting -> why the boost's rows that cannot be changed cannot, now."""
    if not taken:
        return {"boost_enabled": NO_SWITCH}
    return {} if on else {"sdr_as_hdr": "Turn on Boost brightness to use this."}


def boost_values(status, taken):
    """The boost page's values, in BOOST_ROWS' order, from Kodi's numbers only."""
    if not taken or not status:
        empty = NEWER if not taken else LATER
        return ["none yet" if taken else NEWER] + [empty] * (len(BOOST_ROWS) - 1)
    sdr = status["film"] == "sdr"
    used = "×%.2f" % status["used" if sdr else "multiplier"] if status["boost"] else "boost off"
    if sdr:
        limit = "70 %% of peak: %d nits" % round(status["cap"])
        white = "%d nits" % round(status["white"]) if "white" in status else "plain SDR"
    else:
        limit = "TV peak: %d nits" % round(status["peak"])
        white = "SDR films only"
    return [FILMS[status["film"]], "%.1f %%" % status["open"], "%d %%" % round(status["transmission"]),
            "×%.2f" % status["calculated"], used,
            "%d nits" % round(status["peak"]), limit, white]
# the first section's Glasses card: the kind of glasses, and what its section is for
GLASSES = {"pi": "Bluetooth shutter glasses\nPairing and emitter",
           "board": "VESA emitter glasses\nPairing and emitter"}
# the help of the rows that only say something, each with why it cannot be changed
EMITTER_HELP = "The emitter detected on the box's USB ports.\n\nRead only."
REDRAW_HELP = ("The TV draws each picture line by line, from top to bottom. This is how long that takes.\n\n"
               "It depends on the refresh rate of the 3D display mode: the faster the refresh rate, the "
               "shorter the time.\n\n"
               "120 Hz: 8000 µs\n165 Hz: 5700 µs\n\n"
               "The film's frame rate does not change it.\n\n"
               "Read only.")
VESA_FIXED = VESA + "\n\nThere is nothing to change here."
VESA_TUNE = "The VESA emitter controls its own lens timing. There is nothing to change here."
VERSION_HELP = "The installed add-on version.\n\nRead only."
FIRMWARE_HELP = ("The firmware running on the Pi. The add-on loads it automatically; add-on updates bring "
                 "new versions.\n\nRead only.")


def grey(text):
    """text as a row that cannot be changed shows it."""
    return "[COLOR grey]%s[/COLOR]" % text if text else ""


def test_blocked(state):
    """Why Test glasses cannot be started now, from the state; "" when it can."""
    if not state.get("board"):
        return ("No emitter found. Connect the Raspberry Pi Zero W to the box's inner USB port, "
                "or connect a VESA board.")
    if state.get("in_3d"):
        return "Stop the 3D film first to test the glasses."
    return ""


# what the right panel shows of a help without scrolling: characters a line, lines
PANEL_CHARS, PANEL_LINES = 30, 21

# the numbers changed on the screen (OK, then Left and Right): lowest, highest, step
RANGES = {
    "start_pause": (0.0, 10.0, 0.1),
    "lens_transmission": (20, 100, 1),
    "lens_red": (80, 120, 1),
    "lens_green": (80, 120, 1),
    "lens_blue": (80, 120, 1),
    "lens_redraw_adjust_us": (core.ADJUST_MIN_US, core.ADJUST_MAX_US, core.ADJUST_STEP_US),
}


def stepped(setting, value, step):
    """value moved one step down (step -1) or up (+1), within the setting's range."""
    lo, hi, by = RANGES[setting]
    moved = min(hi, max(lo, value + step * by))
    return round(moved, 1) if isinstance(by, float) else int(moved)


def value_text(setting, value):
    if setting == "start_pause":
        return "Off" if value <= 0 else "%.1f s" % value
    if setting == "lens_redraw_adjust_us":
        return "%+d µs" % value if value else "0 µs"
    return "%d %%" % value


def status_card(state):
    """The first section's card: (colour of its dot, title, line, what OK does or "").
    The dot and the title's first word are the header status's."""
    colour, head, _ = summary(state)
    if not state.get("board"):
        return colour, head, "Connect the Raspberry Pi Zero W or a VESA board by USB.", ""
    if state.get("in_3d"):
        return colour, ON + ": playing a 3D film", "The emitter is in sync with the film.", ""
    return colour, STANDBY + ": starts with a 3D film", (
        "The glasses start automatically. Use the test to tune them."), "Test glasses"


def emitter_card(state):
    """(title, text) of the first section's card on the emitter: only what it and the
    box report, a line left out where nothing is."""
    path, info = state.get("board"), state.get("info") or {}
    if not path:
        return "Not connected", "No emitter detected on USB."
    pi = state.get("kind") == "pi"
    lines = ["Port: %s" % path]
    firmware = [info.get("version"), "build %s" % state["build"] if state.get("build") else None]
    if any(firmware):
        lines.append("Firmware: %s" % ", ".join(part for part in firmware if part))
    if info.get("address"):
        lines.append("Bluetooth: %s" % info["address"])
    if state.get("in_3d") and info.get("broadcast"):
        lines.append("Broadcasting to the glasses")
    heard = info.get("glasses") or []
    if heard:
        lines.append("")
    for address, battery in heard:
        lines += ["Glasses %s" % address,
                  "   battery %d %%" % battery if battery >= 0 else "   battery not reported"]
    return "Raspberry Pi connected" if pi else "VESA board connected", "\n".join(lines)


def glasses_card(kind):
    return GLASSES.get(kind, "No emitter found")


def picture_card(sdr_as_hdr, transmission, colour, boost=None):
    """boost: on or off, None on a system without the switch."""
    tint = "Lens tint %d / %d / %d" % tuple(colour)
    sdr = "SDR 3D films in HDR: %s" % ("on" if sdr_as_hdr else "off")
    if boost is None:
        return "%s\nLens transmission %d %%\n%s" % (sdr, transmission, tint)
    if not boost:
        return "Boost: off\nSDR 3D films play in SDR\n%s, Dolby Vision only" % tint
    return "Boost: on, lens transmission %d %%\n%s\n%s" % (transmission, sdr, tint)


def timing_summary(board, closed):
    """What the lens timing row says of its page."""
    if board:
        return "VESA emitter"
    return "closed during redraw" if closed else "open during redraw"


def delay_value(delays, rate):
    """A film rate's delay as its row says it; "…" until the service has said it."""
    return "%d µs" % delays[rate] if rate in delays else "…"


def marked(value, mark):
    return "%s  %s" % (value, mark) if value else mark


def being_changed(value):
    return "\u2039 %s \u203a" % value


def panel_fits(text):
    """Whether the right panel shows all of a help without scrolling (an estimate by length)."""
    return sum(len(textwrap.wrap(line, PANEL_CHARS)) or 1 for line in text.split("\n")) <= PANEL_LINES


def menu_items(setting=None, value=None, typed=False, help_text="", panel=True):
    """What Menu offers on a row that is not On/Off, only what is of use: "reset" for a
    number away from its default, "type" for a delay, "help" where there is no panel or it
    cannot show it all."""
    items = []
    if setting in DEFAULTS and value != DEFAULTS[setting]:
        items.append("reset")
    if typed:
        items.append("type")
    if help_text and not (panel and panel_fits(help_text)):
        items.append("help")
    return items


def menu_word(items):
    """The footer's word for menu_items, None for nothing."""
    words = {"reset": "reset", "type": "type a value", "help": "help"}
    return ", ".join(words[item] for item in items) or None


def hint(row, editing=False, verb=None, menu=None, back="sections"):
    """The footer for the focused row: row "sidebar", "value", "action", "page" or "fixed" (one
    that cannot be changed); menu: what Menu offers on it ("all values", "reset", "help"...),
    None for nothing."""
    if row == "sidebar":
        return "Up/Down: section    OK: open it    Back: close"
    if editing:
        return "Left/Right: change    OK or Back: done"
    rest = "%sBack: %s" % ("Menu: %s    " % menu if menu else "", back)
    if row == "fixed":
        return "Cannot be changed    " + rest
    ok = {"value": "change", "page": "open the page"}.get(row, verb or "select")
    return "OK: %s    %s" % (ok, rest)

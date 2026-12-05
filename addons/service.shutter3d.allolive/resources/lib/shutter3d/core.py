"""Frame-sequential 3D, free of Kodi and of the box. Kodi shows the eyes
alternately on every vsync; the kernel reports each one on
/sys/class/video/fa_sync as "<vsync> <ns> <L|R|->"."""

import os


def parse_fa_sync(text):
    """/sys/class/video/fa_sync: (vsync, ns, eye) or None for "off"."""
    parts = text.split()
    if len(parts) != 3:
        return None
    try:
        return int(parts[0]), int(parts[1]), parts[2]
    except ValueError:
        return None


def sync_line(vsync, ns, eye):
    """The board's sync message for one vsync: its number and time in
    microseconds, both mod 2^32."""
    return "S %d %d %s\n" % (vsync & 0xFFFFFFFF, (ns // 1000) & 0xFFFFFFFF, eye)


# ---- the lens window, told to Kodi -------------------------------------------

# how long into each eye's refresh its lens opens, in us, while an emitter is
# connected: Kodi brightens Dolby Vision 3D by what the shut lenses take
LENS_FILE = "/run/shutter3d/lens"


def lens_told(kind, window_us):
    """What Kodi is told for the emitter connected ("pi", "board" or ""): the
    3D base's lens window with a Pi; None, so no boost, for any other emitter
    or none, and outside 3D."""
    return window_us if kind == "pi" else None


def tell_lens(us, path=None):
    """us into the lens file, written whole; None takes the file away. False
    when it could not."""
    return tell(None if us is None else "%d" % us, path or LENS_FILE)


def tell(text, path):
    try:
        if text is None:
            if os.path.exists(path):
                os.remove(path)
            return True
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".new", "w") as f:
            f.write(text + "\n")
        os.replace(path + ".new", path)
        return True
    except OSError:
        return False


TINT_FILE = "/run/shutter3d/tint"


TRANSMISSION_FILE = "/run/shutter3d/transmission"


def transmission_told(kind, percent):
    """What Kodi is told about the light an open lens lets through, as a share;
    None, so all of it, without a Pi or at 100 %."""
    if kind != "pi" or not 0 < percent < 100:
        return None
    return "%.3f" % (percent / 100.0)


SDR_FILE = "/run/shutter3d/sdr_hdr"


def sdr_told(kind, on):
    """What Kodi is told about SDR 3D films: "1" to send them as HDR with a Pi;
    None, so SDR stays SDR, otherwise."""
    return "1" if kind == "pi" and on else None


# ---- the boost: its switch told to Kodi, its numbers told back -------------------

BOOST_FILE = "/run/shutter3d/boost"
# Kodi's: there once it starts on a system that takes the switch
BOOST_TAKEN_FILE = "/run/shutter3d/kodi_boost"
# Kodi's: the numbers of the last boost it worked out, one "name value" a line
BOOST_STATUS_FILE = "/run/shutter3d/boost_status"


def boost_told(kind, on):
    """What Kodi is told about the boost: "0" with a Pi and the boost off; None, so
    brightened, otherwise."""
    return "0" if kind == "pi" and not on else None


def boost_taken():
    """Whether this system's Kodi takes the boost switch."""
    return os.path.exists(BOOST_TAKEN_FILE)


def parse_boost_status(text):
    """Kodi's numbers of a boost: {"film": "dv" or "sdr", name: value}, or None."""
    found = {}
    for line in (text or "").splitlines():
        name, _, value = line.partition(" ")
        if name == "film":
            found[name] = value
            continue
        try:
            found[name] = float(value)
        except ValueError:
            return None
    needed: tuple[str, ...] = ("open", "open_us", "transmission", "calculated", "boost", "multiplier", "peak")
    if found.get("film") == "sdr":
        needed += ("cap", "used")
    elif found.get("film") != "dv":
        return None
    return found if all(name in found for name in needed) else None


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read(4096)
    except (OSError, UnicodeError):
        return ""


def tint_told(kind, red, green, blue):
    """What Kodi is told about the lenses' colour, as three gains; None, so no
    tint, without a Pi or with all three alike."""
    if kind != "pi" or red == green == blue:
        return None
    return "%.3f %.3f %.3f" % (red / 100.0, green / 100.0, blue / 100.0)


# ---- the lens window ---------------------------------------------------------

PICTURE_STEP_US = 100           # the send time is rounded up to this
BASE_MIN_HZ = 96                # a mode this fast is a 3D base (120, 144, 165), not the GUI's
PICTURE_US_1080P120 = 8000      # 1080 of 1125 lines at 120 Hz: the base without a faster one


def parse_vinfo(text):
    """/sys/class/display/vinfo: (active lines, line length in pixels, lines
    per frame, pixel clock in kHz) of the mode being sent, or None."""
    fields: dict[str, str] = {}
    for line in (text or "").splitlines():
        key, _, value = line.partition(":")
        fields.setdefault(key.strip(), value.strip())
    try:
        timing = tuple(int(fields[k]) for k in ("height", "htotal", "vtotal", "video_clk"))
    except (KeyError, ValueError):
        return None
    return timing if all(v > 0 for v in timing) else None


def is_3d_base(timing):
    """The mode (parse_vinfo's timing) is fast enough to carry frame-sequential 3D."""
    if not timing:
        return False
    _, htotal, vtotal, clock_khz = timing
    return clock_khz * 1000 >= BASE_MIN_HZ * htotal * vtotal


def picture_us(timing):
    """How long the box takes to send one picture of the mode (parse_vinfo's
    timing), in us rounded up to 100: its active lines at its pixel clock, so
    any mode a sink lists is read as it is. VRR slows the refresh by lengthening
    the blanking after the picture, so this does not change with the film
    rate. None without a timing."""
    if not timing:
        return None
    lines, htotal, _, clock_khz = timing
    step = clock_khz * PICTURE_STEP_US
    return -(-lines * htotal * 1000 // step) * PICTURE_STEP_US


DISPLAY_VINFO = "/sys/class/display/vinfo"   # the HDMI mode's timing: lines, line length, pixel clock


def read_sysfs(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError:
        return None


def base_picture_us(timing):
    """picture_us of a 3D base mode, None for any other (the GUI's)."""
    return picture_us(timing) if is_3d_base(timing) else None


# The HDMI driver's frame-sequential 3D: "off", "refused <why>", or while it plays
# "on <film Hz> <refresh Hz> <base mode> <base Hz> <N> <scan us>", the scan being the
# time the base mode takes to send one eye's picture. While it plays, Kodi and
# /sys/class/display show the 3D mode Kodi asked for, not the 2D base that carries it.
FS3D_STATE = "/sys/class/amhdmitx/amhdmitx0/fs3d_state"


def parse_fs3d_state(text):
    """fs3d_state while 3D plays: {"film", "refresh" (Hz), "base", "base_hz", "n",
    "scan_us"}; None otherwise (off, refused, a build without it)."""
    parts = (text or "").split()
    if len(parts) != 7 or parts[0] != "on":
        return None
    try:
        return {"film": float(parts[1]), "refresh": float(parts[2]), "base": parts[3],
                "base_hz": int(parts[4]), "n": int(parts[5]), "scan_us": int(parts[6])}
    except ValueError:
        return None


def scan_picture_us(state):
    """picture_us of the base under the driver's 3D (parse_fs3d_state), rounded up
    to 100 as picture_us rounds; None without one."""
    if not state or state["scan_us"] <= 0:
        return None
    return -(-state["scan_us"] // PICTURE_STEP_US) * PICTURE_STEP_US


def picture_now_us(fs3d, timing):
    """The time the box takes to send one eye's picture now: the driver's 3D base
    while it plays one, else the mode being sent while it is a 3D base, else None."""
    us = scan_picture_us(fs3d)
    return us if us is not None else base_picture_us(timing)


def opening(closed, adjust_us, picture=None):
    """How long into each eye's frame its lens opens, in us (it stays open
    until the other eye's frame starts). Closed during the redraw: both lenses stay
    closed for the redraw time at the start of each eye's frame, then that
    eye's lens opens until the next; the redraw time is the time the box takes
    to send a picture in this HDMI mode, plus the adjustment. Open: the whole
    frame (brightest, some crosstalk). The 3D glasses delay moves the window
    in time, not this. picture: picture_now_us, or picture_us of the mode."""
    if not closed:
        return 0
    return max(0, (picture or PICTURE_US_1080P120) + adjust_us)


def open_estimate_us(fps, closed, adjust_us, picture=None):
    """How long each eye's lens is open in each of its refreshes, in a film at fps:
    the frame less what opening() takes of it."""
    return max(0, int(round(1e9 / display_mhz(fps) - opening(closed, adjust_us, picture))))


def snap(us, step, lo, hi):
    """us on a setting's steps, inside its range."""
    return max(lo, min(hi, int(round(us / float(step))) * step))


# the lens_redraw_adjust_us setting's range and step (settings.xml)
ADJUST_MIN_US, ADJUST_MAX_US, ADJUST_STEP_US = -3000, 8000, 100


# ---- the delay per film rate, set from the settings ----------------------------

# Kodi's 3D glasses delay: just over an eye pair (two frames) either way at
# 95.904 Hz, so eyes that start swapped are mid-range rather than at the end
DELAY_MIN_US, DELAY_MAX_US, DELAY_STEP_US = -21000, 21000, 100
FILM_RATES = (23.976, 24.0, 25.0, 29.97, 30.0)     # 3D film rates, a test pattern each
OTHER_RATES = (50.0, 59.94, 60.0)


def delay_key(delays, rate):
    """The rate whose delay a film at `rate` ("47.952") uses: its own if kept, else the
    nearest rate a delay is set for."""
    if rate in delays:
        return rate
    return rate_name(min(FILM_RATES + OTHER_RATES, key=lambda r: abs(r - float(rate))))


def rate_name(fps):
    """A film rate as the delays are kept under ("23.976", "24")."""
    return "%g" % fps


def display_mhz(fps):
    """The refresh frame-sequential 3D shows a film rate at: each eye twice."""
    return int(round(fps * 4000))


def emitter_delay(us, rate=None):
    """The delay within one frame either way, which the emitters reach: two
    frames later is the same timing. Frames at 4x the film rate (23.976 until
    one is known)."""
    frame = 1e9 / display_mhz(float(rate) if rate else FILM_RATES[0])
    return int(round((us + frame) % (2 * frame) - frame))


def delay_message(rate, us):
    """What the screen tells the service: the delay for a film rate
    ("23.976" at -400 us -> "delay_23p976_-400")."""
    return "delay_%s_%d" % (rate.replace(".", "p"), us)


def parse_delay_message(method):
    """(rate, us) from delay_message(), or None."""
    parts = method.split("_")
    if len(parts) != 3 or parts[0] != "delay":
        return None
    try:
        return parts[1].replace("p", "."), int(parts[2])
    except ValueError:
        return None


def clamp_delay(us):
    """The delay's range and 100 us steps (Kodi's, when Kodi kept it)."""
    return snap(us, DELAY_STEP_US, DELAY_MIN_US, DELAY_MAX_US)


# ---- the picture's and the subtitles' depth per film -----------------------------

DEPTH_MAX = 20                  # px either way, as Kodi had it


def clamp_depth(px):
    return max(-DEPTH_MAX, min(DEPTH_MAX, int(px)))


def depth_label(px):
    """As Kodi wrote it: which way the picture went ("4 px closer")."""
    if px == 0:
        return "0 px"
    return "%d px %s" % (abs(px), "closer" if px > 0 else "further")


# The slider dialog asks the service for a value: set_<what>_<value>
SLIDERS = ("depth", "subtitledepth")


def set_message(what, value):
    return "set_%s_%d" % (what, value)


def parse_set_message(method):
    """(what, value) from set_message(), or None."""
    parts = method.split("_")
    if len(parts) != 3 or parts[0] != "set" or parts[1] not in SLIDERS:
        return None
    try:
        return parts[1], int(parts[2])
    except ValueError:
        return None


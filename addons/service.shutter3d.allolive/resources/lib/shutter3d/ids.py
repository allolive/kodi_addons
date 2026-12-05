"""What the service and the screen share."""

import json

import xbmc
import xbmcaddon
import xbmcgui

ADDON = xbmcaddon.Addon()
ADDON_ID = ADDON.getAddonInfo("id")
# Kodi's 3D glasses delay while Kodi kept it: read once from its settings file on disk
# (Kodi no longer has the setting)
DELAY_SETTING = "videoscreen.fs3ddelay"
GUISETTINGS = "special://profile/guisettings.xml"
# Kodi drops a setting it no longer has when it next saves its file, which can be
# before this add-on first runs: the copies that kept it, looked at in this order.
# The image copies the file once before Kodi's first start without the setting
# (yacer's fs3d-delay-copy); the sync engine copied it once when it moved Kodi's
# audio devices.
GUISETTINGS_COPIES = ("special://profile/guisettings.xml.fs3d-bak",
                      "special://profile/guisettings.xml.yse-bak")
# the films' depths Kodi kept, read once (films.py); the add-on's own file
KODI_FILMS = ("special://profile/films.json", "special://profile/stereodepth.json")
FILMS_FILE = "special://profile/addon_data/%s/films.json" % ADDON_ID
# the numbers of the last boost Kodi worked out, kept over a restart
BOOST_KEPT_FILE = "special://profile/addon_data/%s/boost_status.txt" % ADDON_ID
# Kodi adds this to the subtitles' 3D depth, after its choice of the disc's or the
# configured one; never shown in Kodi's settings
SUBTITLE_DEPTH_SETTING = "subtitles.stereoscopicdepthoffset"
# the driver moves the eyes' pictures apart by this many pixels (the opposite of the depth)
FA_DEPTH = "/sys/module/aml_media/parameters/fa_depth"
# the yacer control that lets Kodi offer 3D on a VRR display (Kodi's "Hardware based")
FS3D_CONTROL_SETTING = "coreelec.amlogic.framesequential3d"
STATE_PROPERTY = ADDON_ID + ".state"     # the board link's state(), as JSON, on the Home window
KIND_PROPERTY = ADDON_ID + ".kind"       # the emitter connected: "pi", "board" or "" (settings.xml)
NOBOOST_PROPERTY = ADDON_ID + ".noboost"  # "true" on a system without the boost switch (settings.xml)
# for the skin's buttons: the labels of the two depths, and "true" while 3D plays
DEPTH_PROPERTY = ADDON_ID + ".depth"
SUBTITLE_DEPTH_PROPERTY = ADDON_ID + ".subtitledepth"
ACTIVE_PROPERTY = ADDON_ID + ".active"
HOME = 10000


def tell_service(method):
    """delay_<rate>_<us>, set_<what>_<value>, lens (the service's
    onNotification)."""
    xbmc.executebuiltin("NotifyAll(%s,%s)" % (ADDON_ID, method))


def rpc(method, **params):
    """A Kodi JSON-RPC call's result, or None."""
    reply = json.loads(xbmc.executeJSONRPC(json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))
    return reply.get("result")


def read_state():
    try:
        state = json.loads(xbmcgui.Window(HOME).getProperty(STATE_PROPERTY) or "{}")
    except ValueError:
        return {}
    return state if isinstance(state, dict) else {}

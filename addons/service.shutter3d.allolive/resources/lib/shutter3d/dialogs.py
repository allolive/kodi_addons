"""The add-on's list picker and message dialog, as Virtual Sound's: Kodi's select
dialog with two-line rows, and a heading, a text and up to three buttons."""

import xbmcaddon
import xbmcgui

BACK = (xbmcgui.ACTION_PARENT_DIR, xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK)
BUTTONS = (10, 11, 12)


def _open(cls, xml, **kwargs):
    window = cls(xml, xbmcaddon.Addon().getAddonInfo("path"), "Default", "1080i", **kwargs)
    window.doModal()
    result = window.result
    del window
    return result


class Message(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        self.heading = kwargs.get("heading", "")
        self.text = kwargs.get("text", "")
        self.icon = kwargs.get("icon")
        self.buttons = list(kwargs.get("buttons") or [])[:len(BUTTONS)]      # (key, label)
        self.result = None                          # the pressed button's key; Back: the last one's

    def onInit(self):
        self.getControl(1).setLabel(self.heading)
        self.getControl(3).setText(self.text)          # beside the icon
        self.getControl(4).setText(self.text)          # the whole width, without one
        self.setProperty("icon", "msg-%s.png" % self.icon if self.icon else "")
        for i, control in enumerate(BUTTONS):
            button = self.getControl(control)
            button.setVisible(i < len(self.buttons))
            if i < len(self.buttons):
                button.setLabel(self.buttons[i][1])
        self.setFocusId(BUTTONS[0])

    def onClick(self, control):
        if control in BUTTONS[:len(self.buttons)]:
            self.result = self.buttons[BUTTONS.index(control)][0]
            self.close()

    def onAction(self, action):
        if action.getId() in BACK:
            self.result = self.buttons[-1][0] if self.buttons else None
            self.close()


def pick(heading, rows, at=-1):
    """The index of the row chosen of (label, what it is) rows, `at` the one in use, or None."""
    chosen = xbmcgui.Dialog().select(heading, [xbmcgui.ListItem(label, does) for label, does in rows],
                                     preselect=at, useDetails=True)
    return chosen if 0 <= chosen < len(rows) else None


def show(heading, text, icon=None, buttons=(("close", "Close"),)):
    return _open(Message, "script-shutter3d-message.xml", heading=heading, text=text, icon=icon,
                 buttons=buttons)


def ask(heading, text, yes):
    return show(heading, text, "warn", (("yes", yes), ("no", "Cancel"))) == "yes"

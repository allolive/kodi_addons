"""Writes the add-on's windows drawn as Virtual Sound's are, from the same
control definitions: skins/Default/1080i/script-shutter3d-main.xml,
-message.xml and -tune.xml. Usage: python3 skin.py (from anywhere)."""
import os

ADDON = "service.shutter3d.allolive"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "skins", "Default", "1080i")
WHITE = "colors/white.png"
FB = 'fallback="shutter3d-white.png"'
PAGE = "String.IsEqual(Window.Property(page),%s)"       # the page shown (default.py switch_to)
TITLE_TOP = 172            # a page's title: as far under the title bar as the side list's first row
ROWS_TOP = 212             # the middle section's rows, under the title
BOTTOM = 1022              # where the rows end, above the hints (95): 11 whole rows
CARD_H = 210               # a card of the first section, as Virtual Sound's
DROP = '<autoscroll delay="8000" time="3000" repeat="10000">true</autoscroll>'
DELAY_ROWS = (600, 601, 602, 603, 604, 605, 606, 607)   # one per film rate
CROSSTALK_ROWS = (410, 411, 405)      # the delay's page, the lens timing's, the test
TIMING_ROWS = (401, 402, 403, 406, 404)
PICTURE_ROWS = (320, 300, 310, 311, 312, 313, 322)
BOOST_ROWS = (700, 701, 702, 703, 704, 705, 706, 707)  # the boost's numbers
TUNE_ROWS = (41, 45, 42, 44)


def L(i):
    return "$ADDON[%s %d]" % (ADDON, i)


def image(x, y, w, h, texture, extra="", diffuse=None, cid=None, visible=None, anim=""):
    d = ' colordiffuse="%s"' % diffuse if diffuse else ""
    fb = " " + FB if texture == WHITE else ""
    return ('<control type="image"%s><left>%d</left><top>%d</top><width>%d</width><height>%d</height>'
            '<texture%s%s>%s</texture>%s%s%s</control>') % (
        ' id="%d"' % cid if cid else "", x, y, w, h, d, fb, texture, extra,
        "<visible>%s</visible>" % visible if visible else "", anim)


def label(x, y, w, h, text="", font="font12", colour="white", cid=None, align="left", wrap=False,
          aligny="center", scroll=False):
    return ('<control type="label"%s><left>%d</left><top>%d</top><width>%d</width><height>%d</height>'
            '<font>%s</font><textcolor>%s</textcolor><shadowcolor>text_shadow</shadowcolor><align>%s</align>'
            '<aligny>%s</aligny>%s<label>%s</label></control>') % (
        ' id="%d"' % cid if cid else "", x, y, w, h, font, colour, align, aligny,
        "<wrapmultiline>true</wrapmultiline>" if wrap else ("<scroll>true</scroll>" if scroll else ""), text)


def textbox(x, y, w, h, cid, font="font12", colour="grey", text="", scroll=True):
    """A text that is shown whole: what does not fit scrolls itself."""
    return ('<control type="textbox" id="%d"><left>%d</left><top>%d</top><width>%d</width><height>%d</height>'
            '%s<font>%s</font><textcolor>%s</textcolor><shadowcolor>text_shadow</shadowcolor>'
            '<label>%s</label></control>') % (cid, x, y, w, h, DROP if scroll else "", font, colour, text)


def panel(x, y, w, h, title=None, visible=None):
    parts = [image(x, y, w, h, WHITE, diffuse="dialog_tint")]
    if title:
        parts.append(image(x + 30, y + 28, 6, 36, WHITE, diffuse="button_focus"))
        parts.append(label(x + 52, y + 26, w - 80, 40, title, colour="grey"))
    body = "\n".join(parts)
    if visible:
        return "<control type=\"group\"><visible>%s</visible>\n%s\n</control>" % (visible, body)
    return body


def nav(up=None, down=None, left=None, right=None):
    return "".join("<%s>%s</%s>" % (tag, v, tag) for tag, v in
                   (("onup", up), ("ondown", down), ("onleft", left), ("onright", right)) if v is not None)


def row(cid, w, h=70, navs=""):
    """A value row: label left, value right in label2, the full-width bar only on focus."""
    return ('<control type="button" id="%d"><width>%d</width><height>%d</height><font>font13</font>'
            '<textoffsetx>30</textoffsetx><aligny>center</aligny><wrapmultiline>true</wrapmultiline>'
            '<textcolor>white</textcolor><focusedcolor>white</focusedcolor><disabledcolor>grey</disabledcolor>'
            '<shadowcolor>text_shadow</shadowcolor><texturefocus colordiffuse="button_focus" %s>%s</texturefocus>'
            '<texturenofocus/>%s<label></label></control>') % (cid, w, h, FB, WHITE, navs)


def button(cid, x, y, w, h, text="", navs="", nofocus=True):
    pos = "<left>%d</left><top>%d</top>" % (x, y) if x is not None else ""
    nf = '<texturenofocus border="40">buttons/dialogbutton-nofo.png</texturenofocus>' if nofocus else \
        "<texturenofocus/>"
    return ('<control type="button" id="%d">%s<width>%d</width><height>%d</height><font>font13</font>'
            '<align>center</align><aligny>center</aligny><wrapmultiline>true</wrapmultiline>'
            '<textcolor>white</textcolor><focusedcolor>white</focusedcolor>'
            '<disabledcolor>grey</disabledcolor><shadowcolor>text_shadow</shadowcolor>'
            '<texturefocus border="40" colordiffuse="button_focus">buttons/dialogbutton-fo.png</texturefocus>%s%s'
            '<label>%s</label></control>') % (cid, pos, w, h, nf, navs, text)


def group(cid, visible, body):
    return '<control type="group" id="%d"><visible>%s</visible>\n%s\n</control>' % (cid, visible, "\n".join(body))


def window(default, controls, fade=("200", "150")):
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            "<!-- made by resources/skin.py: change that, then run it -->\n"
            '<window>\n<defaultcontrol always="true">%d</defaultcontrol>\n'
            '<animation effect="fade" time="%s">WindowOpen</animation>\n'
            '<animation effect="fade" time="%s">WindowClose</animation>\n'
            "<controls>\n%s\n</controls>\n</window>\n") % (default, fade[0], fade[1], "\n".join(controls))


# --- the main window --------------------------------------------------------


def frame():
    return [
        image(0, 0, 1920, 1080, WHITE, diffuse="FF101214"),
        "<include>DefaultBackground</include>",
        image(0, 0, 1920, 1080, "shutter3d-bg.jpg"),
        image(0, 0, 1920, 140, WHITE, diffuse="dialog_header_tint"),
        label(80, 22, 1000, 60, "Active 3D for VRR displays", "font32_title"),
        label(80, 82, 1010, 50, "", cid=28, wrap=True),
        label(1100, 6, 740, 66, "", "font13", cid=29, align="right", wrap=True),
        label(80, 1032, 1760, 44, "", colour="grey", cid=95, scroll=True),
        label(460, TITLE_TOP, 680, 40, "", "font13", cid=97, scroll=True),
    ]


def section_list():
    item = ('<control type="image"><left>24</left><top>22</top><width>56</width><height>56</height>'
            '<texture>$INFO[ListItem.Art(icon)]</texture></control>')
    name = ('<control type="textbox"><left>100</left><top>0</top><width>230</width><height>100</height>'
            '<font>font13</font><textcolor>%s</textcolor><aligny>center</aligny><wrapmultiline>true</wrapmultiline>'
            '<label>$INFO[ListItem.Label]</label></control>')
    return """<control type="list" id="9000">
  <left>80</left><top>180</top><width>340</width><height>800</height>
  <orientation>vertical</orientation><scrolltime>0</scrolltime>
  <itemlayout height="100" width="340">%s%s</itemlayout>
  <focusedlayout height="100" width="340">
    <control type="image"><left>0</left><top>0</top><width>340</width><height>100</height><texture colordiffuse="button_focus" %s>%s</texture><visible>Control.HasFocus(9000)</visible></control>
    <control type="image"><left>0</left><top>10</top><width>6</width><height>80</height><texture colordiffuse="button_focus" %s>%s</texture><visible>!Control.HasFocus(9000)</visible></control>
    %s%s
  </focusedlayout>
</control>""" % (item, name % "grey", FB, WHITE, FB, WHITE, item, name % "white")


def card(cid, y, title, text_id, navs):
    return [button(cid, 470, y, 840, CARD_H, navs=navs, nofocus=False),
            label(500, y + 25, 780, 36, title + "  ›", "font13"),
            textbox(500, y + 63, 780, 130, text_id)]


def home():
    """The status card (OK: the glasses test, a test pattern to tune over), the setup,
    whose cards open their pages, and what the emitter reports."""
    vesa = "String.IsEmpty(Window.Property(vesa))"
    body = [
        button(100, 460, 180, 1380, 200, navs=nav(down=130, left=9000)),
        label(490, 205, 80, 60, "[COLOR $INFO[Window.Property(dot)]]●[/COLOR]", "font32_title", align="center"),
        label(590, 205, 840, 60, "", "font32_title", cid=102, scroll=True),
        textbox(590, 270, 840, 86, 103, font="font13"),
        label(1450, 180, 360, 200, "", "font13", cid=104, align="right"),
        panel(460, 410, 860, 610, "SETUP"),
    ]
    body += card(130, 475, L(30010), 133, nav(up=100, down=131, left=9000))
    body.append('<control type="group"><visible>%s</visible>\n%s\n</control>' % (
        vesa, "\n".join(card(131, 475 + CARD_H + 20, L(30071), 134, nav(up=130, left=9000)))))
    body += [panel(1340, 410, 500, 610, "EMITTER"),
             label(1370, 474, 440, 70, "", "font25_title", cid=110, wrap=True),
             textbox(1370, 548, 440, 440, 111)]
    return group(1000, PAGE % "home", body)


def value_rows(gid, page, ids, buttons=()):
    """Value rows take Left/Right in Python, so they have no onleft; the plain
    buttons among them (an action, a page) go back to the section list."""
    rows = []
    for i in ids:
        rows.append(row(i, 860, navs=nav(left=9000) if i in buttons else ""))
    return group(gid, PAGE % page, [
        '<control type="grouplist" id="%d"><left>460</left><top>%d</top><width>860</width><height>%d</height>'
        '<orientation>vertical</orientation><itemgap>4</itemgap>%s</control>' % (
            gid + 1, ROWS_TOP, BOTTOM - ROWS_TOP, "".join(rows))])


def main_window():
    paged = " | ".join(PAGE % n for n in ("glasses", "crosstalk", "delay", "timing", "picture", "boost", "settings"))
    return window(9000, frame() + [
        section_list(), home(),
        value_rows(2000, "glasses", (204, 202, 200), buttons=(204, 202)),
        value_rows(6000, "crosstalk", CROSSTALK_ROWS, buttons=(410, 411, 405)),
        value_rows(8000, "delay", DELAY_ROWS),
        value_rows(4000, "timing", TIMING_ROWS),
        value_rows(3000, "picture", PICTURE_ROWS, buttons=(322,)),
        value_rows(7000, "boost", BOOST_ROWS),
        value_rows(5000, "settings", (500, 501, 502)),
        panel(1360, 180, 480, 840, visible=paged),
        '<control type="group"><visible>%s</visible>%s</control>' % (paged, textbox(1390, 196, 430, 810, 96)),
    ])


# --- the dialogs ------------------------------------------------------------


def message_window():
    buttons = "".join(button(10 + i, None, None, 320, 80) for i in range(3))
    return window(9001, [
        image(0, 0, 1920, 1080, WHITE, diffuse="A0000000"),
        image(410, 230, 1100, 620, WHITE, diffuse="FF15181C"),
        image(410, 230, 1100, 90, WHITE, diffuse="dialog_header_tint"),
        label(450, 240, 1020, 70, "", "font25_title", cid=1),
        image(450, 360, 120, 120, "$INFO[Window.Property(icon)]", cid=2),
        '<control type="group"><visible>!String.IsEmpty(Window.Property(icon))</visible>%s</control>' % textbox(
            610, 350, 860, 370, 3, font="font13", colour="white"),
        '<control type="group"><visible>String.IsEmpty(Window.Property(icon))</visible>%s</control>' % textbox(
            450, 350, 1020, 370, 4, font="font13", colour="white"),
        ('<control type="grouplist" id="9001"><left>450</left><top>745</top><width>1020</width><height>80</height>'
         '<orientation>horizontal</orientation><itemgap>20</itemgap><align>center</align>%s</control>') % buttons,
    ], fade=("150", "100"))


def tune_window():
    """Over the playing test pattern, mid-screen so its top and bottom stay in sight: the same
    rows, a test's own controls (Left/Right change them at once)."""
    return window(41, [
        image(440, 250, 1040, 590, WHITE, diffuse="F015181C"),
        image(440, 250, 1040, 90, WHITE, diffuse="dialog_header_tint"),
        label(480, 260, 960, 70, "", "font25_title", cid=50, scroll=True),
        '<control type="grouplist" id="9000"><left>460</left><top>360</top><width>1000</width><height>296</height>'
        '<orientation>vertical</orientation><itemgap>4</itemgap>%s</control>' % "".join(
            row(i, 1000) for i in TUNE_ROWS),
        textbox(490, 672, 940, 108, 60),
        label(490, 790, 940, 40, "", colour="grey", cid=95),
    ])


WINDOWS = (("script-shutter3d-main.xml", main_window), ("script-shutter3d-message.xml", message_window), ("script-shutter3d-tune.xml", tune_window))


def main():
    for name, make in WINDOWS:
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write(make())
        print(os.path.join(OUT, name))


if __name__ == "__main__":
    main()

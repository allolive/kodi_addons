"""What the screen says about the emitter. No Kodi imports."""

GREEN, GREY = "FF3FD37A", "grey"
# the state's word, first in the header's status and in the first section's card
STANDBY, ON = "Standby", "On"

# the screen's help texts
PAIRING = ("[B]Bluetooth glasses (with the Pi)[/B]\nTo pair new glasses, start a 3D film or the glasses "
           "test, then hold the button on the glasses near the Pi until the lenses flicker. Paired glasses "
           "wake up with the next 3D film and sleep shortly after it ends.\n"
           "[B]VESA emitter[/B]\nPair the glasses as the emitter's manual describes.")
TEST = ("Plays a 3D test pattern at the frame rate you choose. Close one eye: a faint copy of the other "
        "eye's bar is ghosting. Adjust the delay and lens timing with Left and Right until it disappears. "
        "Press Back to end the test.")
DELAYS = ("Shifts the moment the glasses switch eyes. Each frame rate has its own value. Changes apply "
          "immediately, even during playback.")


def summary(state):
    """(colour, title, detail) for the board link's state() dict."""
    path = state.get("board")
    if not path:
        return GREY, "No emitter found", ("Connect the Raspberry Pi Zero W to the box's inner USB port; "
                                          "the add-on starts it within seconds. A VESA board is "
                                          "detected within 30 s.")
    if state.get("kind") == "pi":
        where = "Pi %s, firmware %s, 3D glasses delay %d µs." % (
            path, state.get("build") or "unknown", state.get("delay_us", 0))
    else:
        where = "Board %s, 3D glasses delay %d µs." % (path, state.get("delay_us", 0))
    delays = state.get("delays")
    if delays:
        where += " By frame rate: %s." % ", ".join(
            "%s fps %d µs" % (rate, delays[rate]) for rate in sorted(delays, key=float))
    if state.get("in_3d"):
        return GREEN, ON + ": 3D film", "The emitter is in sync with the film. " + where
    return GREY, STANDBY, "Ready for the next 3D film. " + where

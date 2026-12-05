# Active 3D for VRR displays

The glasses half of frame-sequential 3D, locked to the box's vsync while Kodi
shows the eyes alternately on a 2D display with game VRR:

- **Bluetooth 3D glasses** through a **Raspberry Pi Zero W** (v1.1, not the
  Zero 2 W) plugged into the box with one USB cable, no SD card. The add-on
  starts the Pi itself with the firmware it carries (the latest
  [pi-bt3dsp-firmware](https://github.com/allolive/pi-bt3dsp-firmware)
  release, bundled when the add-on is built), and the Pi broadcasts the
  shutter timing to the glasses (Hi-Shock RF Pro tested).
- Or a **VESA stereo emitter** (Hi-Shock, Monster, Volfoni and alike) through
  a USB board running the
  [promicro-vesa-stereo firmware](https://github.com/allolive/promicro-vesa-stereo-firmware).

## Needs

- The [CoreELEC yacer-patched build](https://github.com/allolive/CoreELEC/tree/yacer)
  with `18-coreelec-frame_sequential_3d`. The box does the
  display side itself: on a TV with game VRR and no HDMI 3D, with *3D on a VRR
  display* on, Kodi offers its own **Hardware based** 3D mode for Blu-ray MVC,
  side-by-side and top-and-bottom films. The HDMI driver keeps the output at
  the TV's fastest 1080p (120 Hz, or 144, 165, 240 Hz where it lists one) with
  game mode, slows it with VRR to a multiple of the film rate, and alternates
  the eyes per refresh, with the menus drawn in both. `/sys/class/video/fa_sync`
  reports each eye, with the vsync's time stamped in the video interrupt, and
  `/sys/class/amhdmitx/amhdmitx0/fs3d_state` the rates and the base mode in use.
- For Bluetooth glasses: a Raspberry Pi Zero W, v1.1, and a micro-USB data
  cable from the box to the Pi's inner port (labelled USB, not PWR). Nothing
  to install on the Pi.
- For Dolby Vision brightened for the glasses (below): a build that also has
  `32-coreelec-3d_glasses_brightness`, and a TV that states its Dolby Vision
  peak. For SDR 3D sent as HDR: a newer one, with the drivers' `fs3d_sdr_hdr`
  conversion; on an older build that switch does nothing.
- Or for a VESA emitter: a Pro Micro 5V (or Leonardo, Micro) with its
  firmware, and an emitter with a VESA stereo input. The firmware's
  [guide](https://github.com/allolive/promicro-vesa-stereo-firmware/blob/main/docs/GUIDE.md)
  covers the parts, the wiring, flashing, and setting it up with this add-on.
- *3D on a VRR display* on (Settings → System → Yacer → Video), and Hardware
  based as the 3D mode: pick it when Kodi asks at the start of a 3D film, or
  make it the preferred mode (Settings → System → Display → Stereoscopic 3D).

## How it works

A Raspberry Pi with no SD card waits on USB in its boot ROM. The service
watches for one and boots it with the firmware the add-on carries, in Python
(the rpiboot protocol over Linux's `/dev/bus/usb`, nothing compiled), within
a few seconds of the Pi being plugged in or the box starting. A Pi still
running an older build, after an add-on update, is told to restart and gets
the new one.

The service then finds the emitter on the box's USB serial ports (the Pi, or
a VESA board) and forwards every vsync to it: its number, the time it was
stamped and the eye. The emitter maps the box clock onto its own, so nothing
on the box's side (USB, Kodi's own load) reaches the glasses' timing. The Pi
turns it into the Bluetooth 3D broadcast, about nine times a second, and the
glasses keep their own timer from it; the board switches its VESA sync pin
in hardware.

Pairing:

- **Bluetooth glasses:** while a 3D film plays (or during *Test glasses*), hold the glasses' button close
  to the Pi until the lenses shutter (Hi-Shock RF Pro: up to 20 s). Paired
  glasses come back on by themselves at the next 3D film, and go to sleep
  about ten seconds after it ends.
- **VESA emitter:** pair the glasses with the emitter as its manual says.

## Closing the lenses while the screen redraws (Bluetooth glasses)

The box sends each picture at the speed of the 3D base mode: 1080 of the
1125 lines of a 1080p 120 Hz frame take 8.0 ms, 1080 of the 1169 lines of an
LG 2025 OLED's 1080p 165 Hz mode 5.6 ms. VRR then lengthens the gap after it
to the film rate (10.4 ms a frame at 95.9 Hz). While the new picture is being drawn
the screen shows parts of both eyes; only in the gap does it show one.

*Crosstalk → Lens timing → Close the lenses while
the screen redraws*:

- **On** (the default): both lenses stay closed for the redraw time at the
  start of each eye's frame, then the eye's lens opens until the next frame.
  No crosstalk, but darker than the whole frame (Dolby Vision films, and SDR
  films sent as HDR, are made up for this, below) (about 2.4 ms open in
  10.4 ms at 95.9 Hz on a 120 Hz base, 4.7 ms on a 165 Hz one). The redraw
  time is the time the box takes to send a picture, from the base mode the
  driver's 3D runs on (its `fs3d_state`), rounded up to 100 µs (8000 µs at
  1080p 120 Hz, 5700 µs at 165 Hz), plus the **Redraw time adjustment**:
  0 (the default) opens the lens as early as the picture allows, more if a
  faint copy of the other eye remains, less for a brighter picture. The
  adjustment holds on any base mode. Settings show the redraw time of the
  last 3D film above it, and the tuning screen shows both ("5700 µs + 200
  µs"). A manual redraw time from before 0.1.12 becomes the adjustment that
  gives the same opening, on the next 3D film.
- **Off:** each lens open its whole frame. Brightest, with some crosstalk.

To move the window earlier or later, use the 3D glasses delay (below): it
moves every eye switch, the window with it.

## Brightness and lens tint (Bluetooth glasses)

Each eye sees the picture for part of the time only. While a Dolby Vision film
plays in this 3D, the yacer build brightens it by exactly that, up to the TV's
own Dolby Vision peak, unless you switch it off (below). The add-on tells Kodi how long
into each eye's frame the lens opens (`/run/shutter3d/lens`, in µs). At 23.976
fps that is about 4.4 times on a 165 Hz base (5700 µs), 8.6 times on a 120 Hz
one (8000 µs), and twice with *Close the lenses while the screen redraws* off.
Where the lens is open too short a time, as at 29.97 and 30 fps on a 120 Hz
base with the lenses closed while the screen redraws, the film plays as
authored.

An open lens is not clear glass either: *Lens transmission* (40 % by default,
a usual figure for LCD shutter glasses) brightens for what it holds back too,
so at 23.976 fps on a 165 Hz base about 11 times, as far as the TV's peak and
its limit on large bright areas allow: Dolby Vision up to the peak, SDR sent as
HDR up to 70 % of it. 100 % leaves it out.

*Boost brightness* (on by default) switches the brightening:

    open  = share of the time an eye's lens is open
    boost = 1 / open / lens transmission

For more brightness lower *Lens transmission* (20 to 100 %). Dolby Vision goes
up to the TV's peak, with the highlights rolled off; SDR sent as HDR keeps its
white at 100 nits x boost and no colour channel above 70 % of the peak; HDR10
and HLG are not brightened. With the boost off Dolby Vision keeps the lens tint
and SDR plays as SDR. A change reaches a playing film within a moment. The
add-on says the switch in `/run/shutter3d/boost`; *Picture → How the boost is
calculated* shows the formula and the numbers Kodi worked out for the last 3D
film (`/run/shutter3d/boost_status`, kept over a restart). On a system without
the switch these rows say they need a newer one.

*Lens tint* makes up for the colour of the lenses, as a red, green and blue
balance (`/run/shutter3d/tint`) that goes into the picture with the
brightness, so only where the film is brightened: raise the colour the lenses
take away. Only the difference between the three counts, and white keeps its
brightness; 100 / 100 / 100 is no tint. The defaults, 100 / 91 / 105, are for
XPAND Vision X105-RF-X1 glasses, from the difference between a calibration made
through a lens and one made without on an LG OLED. Set your own for other
glasses or TVs.

*Play SDR 3D as HDR, brightened* (on by default) sends an SDR 3D film, 3D
Blu-ray included, out as HDR while it plays, whether or not Dolby Vision is
enabled (`/run/shutter3d/sdr_hdr`): white at 100 nits times what the glasses
take, with the same lens tint, up to 70 % of the TV's peak. The TV shows it in
its HDR (game) picture mode, so that mode wants calibrating; the box decodes the
SDR with gamma 2.4 (BT.1886). Menus and subtitles are not brightened. Dolby
Vision films are brightened as above; HDR10 and HLG films are not brightened
yet. A film one of CoreELEC's SDR conversion settings already converts is left
to it. The switch covers any SDR video shown in this 3D, the add-on's own test
patterns included, so tune with it as you watch. It needs a TV that states its
Dolby Vision peak. A change takes effect at the next film.

A VESA emitter sets the lens timing itself and does not say what it is, so with
one there is no brightening and no tint.

## The screen

*Programs → Active 3D for VRR displays* stays open and updates every second.
It is drawn and used as Virtual Sound's screen is. Its sections are down the
left, and the focused row's help is on the right:

- **3D:** a status card, which says what the header says (standby, following a
  film, or no emitter) and whose OK is *Test glasses* (below), the setup
  (*Glasses* and *Picture*, each opening its section) and the emitter as it
  reports itself: connected or not, its port, firmware and, for a Pi, its
  Bluetooth address, whether it broadcasts during a film, and the glasses that
  have sent it a report, with their battery.
- **Glasses:** *Test glasses*, pairing help and the emitter.
- **Crosstalk:** two pages, *3D glasses delay* (one for each film rate) and
  *Lens timing* (closing the lenses while the screen redraws, the redraw time
  and its adjustment, an estimate of the lens open time), and *Test glasses*.
- **Picture:** *Boost brightness*, *Play SDR 3D as HDR*, lens
  transmission, lens tint and *How the boost is calculated*. Not listed with a
  VESA emitter.
- **Settings and maintenance:** the pause at the start of 3D, the add-on's
  version and the Pi's firmware.

Greyed rows only say something: they can be focused to read why, and nothing
changes them. OK on a value turns edit mode on: Left and Right change it, applied at once. The
mode stays on over Up and Down, so the next value row can be changed too (a
read-only row cannot, and leaves it on); OK or Back turns it off. Menu lists an On/Off row's choices,
resets a number that is away from its default, types a delay, and on the first
section shows the help. Back goes to the sections, and from there closes the
screen. With a VESA emitter the rows it sets itself are hidden. The screen
closes if the add-on is updated while it is open. The same settings are also
in Kodi's own add-on settings.

## Tuning the delay

*Crosstalk → 3D glasses delay* has a row for each film rate (23.976, 24, 25, 29.97, 30, 50, 59.94
and 60): OK, then Left and Right move its delay by 100 µs (negative moves the
switch earlier), or Menu types a value. A 3D film playing at that rate takes it
at once. It works the same with the Pi and with a VESA board.

The eye switch delay is the add-on's **3D glasses delay**, one for each film
rate and no other: the screen's drawing time is a different share of the frame
at each rate, so the best delay can differ. It is set on *Crosstalk* and over
the test pattern; there is no control for it in the video's dialogs. A film at
a rate without a row uses the nearest one's.

Up to 0.1.30 there was also one delay beside the rates'. On first start every
rate without its own takes it (before that, the delay Kodi kept as
`videoscreen.fs3ddelay` in `guisettings.xml`, else 0), so nothing changes.

It goes from -21000 to 21000 µs in steps of 100 µs, just over an eye pair
(two frames) each way at 95.9 Hz (a frame lasts 10427 µs). A whole frame
later is the same as swapping the eyes, and a pair later the same as no
delay, so eyes that start swapped are mid-range, not at the end: keep moving
it the way the picture improves. The emitter gets it taken back to within a
frame.

**Test glasses**, on the screen's first section and on *Glasses* and
*Crosstalk*, checks and tunes in one go
(Bluetooth glasses and VESA alike). It needs *3D on a VRR display* and
Hardware based as the preferred 3D mode, as above. The glasses shutter with the
pattern, so new ones can be paired then. It asks for a film rate (23.976, 24, 25, 29.97 or
30 fps) and plays that pattern, full side by side, which the box runs at four times
the rate (95.9, 96, 100, 119.9 or 120 Hz) like a film. A white bar sweeps right in the left eye and
left in the right eye, and each eye carries its name and the rate. Close one
eye: a faint copy of the other eye's bar or name is crosstalk, and where it
shows (top or bottom of the screen) says which way to move the delay. Over
the pattern, mid-screen so the top and the bottom stay in sight, are the
settings' *Lens opening* group and the 3D glasses delay for the pattern's
rate, with the same help: Left/Right change the focused one at once, OK
toggles, and each change reaches the emitter at once. Back or Stop
ends the pattern and brings the screen back. `resources/media/crosstalk.sh` remakes the patterns with
ffmpeg.

The box sends each picture at the base mode's speed, in about 8 ms at 120 Hz
(5.6 ms at 165 Hz), and the rest of the frame is a gap in which the whole
screen shows one eye: on a 120 Hz base about 2.4 ms at 95.9 Hz, 2 ms at
100 Hz, almost none at 119.9 Hz. Glasses open for the whole
frame always see some of the other eye, and the delay only moves it: set it
where the copy is as faint at the top as at the bottom. Glasses or an emitter
that can shorten the opening can remove it (the Monster Vision BC100 emitter
does, with its joystick): shorten the opening to fit the gap, then move the
delay until the copy is gone. A shorter gap at a higher rate may need a shorter
opening.

The light rig in the firmware repository (`tools/lightrig`) measures the
display's drawing time and the lenses against the picture, for setting the
delay by numbers rather than by eye.

## The 3D depth of a film

While 3D plays, the allolive skin's video stream dialog has a *3D depth*
button, and the player's video settings the same button; the player's
subtitle settings have a *3D subtitle depth* button. Each opens a slider from
20 px further to 20 px closer, applied at once, also while paused:

- **3D depth** moves the whole picture closer or further. The add-on gives it
  to the driver (`/sys/module/aml_media/parameters/fa_depth`), which narrows
  the picture so none of it leaves the screen.
- **3D subtitle depth** moves the subtitles Kodi draws, on top of the depth
  they have from the disc or from Kodi's own setting.

Both are kept for the film when it stops (in the add-on's `films.json`, under
the film's library path or its file), and are 0 for a film without them. The
first time it runs, the add-on takes the depths Kodi kept when Kodi had these
sliders (Kodi's `films.json` and `stereodepth.json`); it never writes Kodi's
files.

## Pause at the start of 3D

Shutter glasses take a few seconds to find the emitter. *Pause at the start of
3D* (0 to 10 s, in 0.1 s steps; 0 = off) pauses each film that long once the
box starts showing it in 3D. The box keeps alternating the eyes on the paused
picture, so the glasses sync without missing any of the film. A film you have
paused is left alone, and pressing play during the pause ends it.

## Swapping the eyes

When every film looks inside out, the glasses are a frame out: the way the box
reaches the TV changed (an AVR taken out of the chain, another input, the TV's
game mode), and the 3D glasses delay takes it back, a frame further along.

When one film alone looks inside out, its own eyes are stored the wrong way
round: use Kodi's *Invert stereoscopic 3D mode* in the player's video settings,
which Kodi keeps for that film.

## License

Free for personal and other non-commercial use, not for sale: PolyForm
Noncommercial 1.0.0, see `LICENSE.txt`. For commercial use, ask allolive on
GitHub.

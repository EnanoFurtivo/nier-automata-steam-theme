"""Virtual Xbox 360 controller for driving Steam with real gamepad input (dev only).

Creates a uinput device that looks like a wired Xbox 360 pad (045e:028e), so Steam treats it as
a controller and switches the help strip to controller glyphs. Needs read/write access to
/dev/uinput (no root, no udev rules) and python-evdev.

    python3 -m shared.dev.tools.gamepad press a            # one tap of A
    python3 -m shared.dev.tools.gamepad press a b y        # several taps in a row
    python3 -m shared.dev.tools.gamepad dpad down
    python3 -m shared.dev.tools.gamepad stick left 0 -1    # left stick fully up, then centred
    python3 -m shared.dev.tools.gamepad press a --hold-open 20   # keep the device alive 20 s after
    python3 -m shared.dev.tools.gamepad chord rb --profile ps4  # Steam screenshot while a game runs

From Python:

    from shared.dev.tools.gamepad import Gamepad
    with Gamepad() as pad:
        pad.press("a"); pad.dpad("down"); pad.hold("lb", 0.5)

The device disappears as soon as the process exits or the `with` block ends.
"""
import argparse
import sys
import time

VENDOR = 0x045E
PRODUCT = 0x028E
VERSION = 0x0110
NAME = "Microsoft X-Box 360 pad"
BUS_USB = 0x03

# Device identities. "xbox360" (default) is what Steam shows glyphs for. "ps4" exists because,
# with Steam's default settings, Steam Input is OFF for Xbox pads (xinput passthrough), so the
# guide-button chords (Guide + RB = screenshot) only work on a pad Steam Input handles: with
# PlayStation support on, a PS4-looking pad gets them.
PROFILES = {
    "xbox360": dict(name=NAME, vendor=VENDOR, product=PRODUCT, version=VERSION),
    "ps4": dict(name="Sony Interactive Entertainment Wireless Controller",
                vendor=0x054C, product=0x09CC, version=0x8111),
}

# friendly name -> evdev key code name (Linux xpad layout)
BUTTONS = {
    "a": "BTN_SOUTH",
    "b": "BTN_EAST",
    "x": "BTN_NORTH",   # xpad reports X as BTN_NORTH (= BTN_X)
    "y": "BTN_WEST",    # and Y as BTN_WEST (= BTN_Y)
    "lb": "BTN_TL",
    "rb": "BTN_TR",
    "back": "BTN_SELECT",
    "view": "BTN_SELECT",
    "start": "BTN_START",
    "menu": "BTN_START",
    "guide": "BTN_MODE",
    "steam": "BTN_MODE",
    "home": "BTN_MODE",
    "ls": "BTN_THUMBL",
    "l3": "BTN_THUMBL",
    "rs": "BTN_THUMBR",
    "r3": "BTN_THUMBR",
}
ALIASES = {"select": "back", "mode": "guide", "thumbl": "ls", "thumbr": "rs",
           "l1": "lb", "r1": "rb", "south": "a", "east": "b", "north": "x", "west": "y"}
TRIGGERS = {"lt": "ABS_Z", "l2": "ABS_Z", "rt": "ABS_RZ", "r2": "ABS_RZ"}
DPAD = {"up": ("ABS_HAT0Y", -1), "down": ("ABS_HAT0Y", 1),
        "left": ("ABS_HAT0X", -1), "right": ("ABS_HAT0X", 1)}
STICKS = {"left": ("ABS_X", "ABS_Y"), "right": ("ABS_RX", "ABS_RY")}
STICK_MAX = 32767


def button_code_name(name):
    """evdev code name for a friendly button name ('a', 'lb', 'start', 'l3'...)."""
    key = name.strip().lower()
    key = ALIASES.get(key, key)
    if key not in BUTTONS:
        raise ValueError(f"botón desconocido: {name!r} (conocidos: {', '.join(sorted(BUTTONS))})")
    return BUTTONS[key]


def stick_value(v):
    """Map -1.0..1.0 to the signed 16-bit axis range (clamped)."""
    v = max(-1.0, min(1.0, float(v)))
    return int(round(v * STICK_MAX))


def capabilities(ecodes):
    """uinput capability table for an Xbox 360 pad, built from an evdev.ecodes module."""
    from evdev import AbsInfo
    keys = sorted({getattr(ecodes, n) for n in BUTTONS.values()})
    axis = AbsInfo(value=0, min=-32768, max=32767, fuzz=16, flat=128, resolution=0)
    trig = AbsInfo(value=0, min=0, max=255, fuzz=0, flat=0, resolution=0)
    hat = AbsInfo(value=0, min=-1, max=1, fuzz=0, flat=0, resolution=0)
    absolute = [(ecodes.ABS_X, axis), (ecodes.ABS_Y, axis), (ecodes.ABS_RX, axis),
                (ecodes.ABS_RY, axis), (ecodes.ABS_Z, trig), (ecodes.ABS_RZ, trig),
                (ecodes.ABS_HAT0X, hat), (ecodes.ABS_HAT0Y, hat)]
    return {ecodes.EV_KEY: keys, ecodes.EV_ABS: absolute}


class Gamepad:
    """A virtual Xbox 360 pad. Use as a context manager, or call open()/close()."""

    def __init__(self, settle=1.0, tap=0.08, profile="xbox360"):
        self.ident = PROFILES[profile]
        self.settle = settle    # seconds to let Steam pick the device up after creation
        self.tap = tap          # how long a press is held down
        self.dev = None

    def open(self):
        from evdev import UInput, ecodes
        self._ec = ecodes
        self.dev = UInput(capabilities(ecodes), bustype=BUS_USB, **self.ident)
        time.sleep(self.settle)
        return self

    def close(self):
        if self.dev is not None:
            self.dev.close()
            self.dev = None

    def __enter__(self):
        return self.open()

    def __exit__(self, *exc):
        self.close()

    @property
    def path(self):
        return self.dev.device.path if self.dev and self.dev.device else None

    def _emit(self, etype, code_name, value):
        self.dev.write(etype, getattr(self._ec, code_name), value)
        self.dev.syn()

    def down(self, button):
        self._emit(self._ec.EV_KEY, button_code_name(button), 1)

    def up(self, button):
        self._emit(self._ec.EV_KEY, button_code_name(button), 0)

    def press(self, button, gap=0.25):
        """Tap a button (or a trigger: 'lt'/'rt'), then wait `gap` seconds."""
        if button.lower() in TRIGGERS:
            self.trigger(button, 1.0, hold=self.tap)
        else:
            self.down(button)
            time.sleep(self.tap)
            self.up(button)
        time.sleep(gap)

    def hold(self, button, seconds):
        if button.lower() in TRIGGERS:
            self.trigger(button, 1.0, hold=seconds)
            return
        self.down(button)
        time.sleep(seconds)
        self.up(button)

    def chord(self, button, guide_hold=1.0):
        """Hold Guide, tap `button`, release Guide: a Steam guide chord (needs Steam Input on
        for this pad, e.g. profile="ps4"). chord("rb") takes a Steam screenshot in a game."""
        self.down("guide")
        time.sleep(guide_hold)
        self.down(button)
        time.sleep(0.3)
        self.up(button)
        time.sleep(0.3)
        self.up("guide")

    def trigger(self, name, value=1.0, hold=None):
        """Set a trigger (0..1); with `hold`, release it after that many seconds."""
        code = TRIGGERS[name.lower()]
        self._emit(self._ec.EV_ABS, code, int(round(max(0.0, min(1.0, value)) * 255)))
        if hold is not None:
            time.sleep(hold)
            self._emit(self._ec.EV_ABS, code, 0)

    def dpad(self, direction, gap=0.25):
        axis, value = DPAD[direction.lower()]
        self._emit(self._ec.EV_ABS, axis, value)
        time.sleep(self.tap)
        self._emit(self._ec.EV_ABS, axis, 0)
        time.sleep(gap)

    def stick(self, which, x, y, hold=0.2, recentre=True):
        """Move a stick to (x, y) in -1..1 (y = -1 is up), optionally back to centre."""
        ax, ay = STICKS[which.lower()]
        self.dev.write(self._ec.EV_ABS, getattr(self._ec, ax), stick_value(x))
        self.dev.write(self._ec.EV_ABS, getattr(self._ec, ay), stick_value(y))
        self.dev.syn()
        time.sleep(hold)
        if recentre:
            self.dev.write(self._ec.EV_ABS, getattr(self._ec, ax), 0)
            self.dev.write(self._ec.EV_ABS, getattr(self._ec, ay), 0)
            self.dev.syn()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m shared.dev.tools.gamepad", description=__doc__.split("\n")[0])
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--hold-open", type=float, default=0.0, metavar="S",
                        help="keep the device alive S seconds after the input")
    common.add_argument("--settle", type=float, default=1.0, help="wait after creating the device")
    common.add_argument("--profile", choices=sorted(PROFILES), default="xbox360")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("press", parents=[common], help="tap one or more buttons (a b x y lb rb lt rt back start guide ls rs)")
    p.add_argument("buttons", nargs="+")
    p = sub.add_parser("hold", parents=[common], help="hold a button for N seconds")
    p.add_argument("button")
    p.add_argument("seconds", type=float)
    p = sub.add_parser("dpad", parents=[common], help="tap d-pad directions")
    p.add_argument("dirs", nargs="+", choices=sorted(DPAD))
    p = sub.add_parser("stick", parents=[common], help="move a stick to X Y (-1..1) and back to centre")
    p.add_argument("which", choices=sorted(STICKS))
    p.add_argument("x", type=float)
    p.add_argument("y", type=float)
    p.add_argument("--time", type=float, default=0.2)
    p = sub.add_parser("chord", parents=[common], help="hold Guide and tap a button (rb = screenshot, with --profile ps4)")
    p.add_argument("button")
    sub.add_parser("idle", parents=[common], help="create the device and send nothing")
    args = ap.parse_args(argv)
    with Gamepad(settle=args.settle, profile=args.profile) as pad:
        if args.cmd == "press":
            for b in args.buttons:
                pad.press(b)
        elif args.cmd == "hold":
            pad.hold(args.button, args.seconds)
        elif args.cmd == "dpad":
            for d in args.dirs:
                pad.dpad(d)
        elif args.cmd == "chord":
            pad.chord(args.button)
        elif args.cmd == "stick":
            pad.stick(args.which, args.x, args.y, hold=args.time)
        if args.hold_open:
            time.sleep(args.hold_open)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Offline checks for the virtual gamepad's name mapping (no device is created)."""
import unittest

from shared.dev.tools import gamepad


class ButtonNames(unittest.TestCase):
    def test_face_buttons_follow_xpad(self):
        self.assertEqual(gamepad.button_code_name("a"), "BTN_SOUTH")
        self.assertEqual(gamepad.button_code_name("b"), "BTN_EAST")
        self.assertEqual(gamepad.button_code_name("x"), "BTN_NORTH")
        self.assertEqual(gamepad.button_code_name("y"), "BTN_WEST")

    def test_aliases_and_case(self):
        self.assertEqual(gamepad.button_code_name("L1"), "BTN_TL")
        self.assertEqual(gamepad.button_code_name("select"), "BTN_SELECT")
        self.assertEqual(gamepad.button_code_name("steam"), "BTN_MODE")
        self.assertEqual(gamepad.button_code_name(" r3 "), "BTN_THUMBR")

    def test_unknown_button_raises(self):
        with self.assertRaises(ValueError):
            gamepad.button_code_name("z")

    def test_stick_values_clamp(self):
        self.assertEqual(gamepad.stick_value(0), 0)
        self.assertEqual(gamepad.stick_value(1), 32767)
        self.assertEqual(gamepad.stick_value(-1), -32767)
        self.assertEqual(gamepad.stick_value(5), 32767)

    def test_device_ids_are_xbox360(self):
        self.assertEqual((gamepad.VENDOR, gamepad.PRODUCT), (0x045E, 0x028E))

    def test_profiles(self):
        self.assertEqual(gamepad.PROFILES["xbox360"]["vendor"], 0x045E)
        self.assertEqual((gamepad.PROFILES["ps4"]["vendor"], gamepad.PROFILES["ps4"]["product"]),
                         (0x054C, 0x09CC))
        with self.assertRaises(KeyError):
            gamepad.Gamepad(profile="n64")

    def test_every_code_exists_in_evdev(self):
        try:
            from evdev import ecodes
        except ImportError:
            self.skipTest("python-evdev no está instalado")
        for code in set(gamepad.BUTTONS.values()) | set(gamepad.TRIGGERS.values()):
            self.assertTrue(hasattr(ecodes, code), code)
        caps = gamepad.capabilities(ecodes)
        self.assertEqual(len(caps[ecodes.EV_ABS]), 8)


if __name__ == "__main__":
    unittest.main()

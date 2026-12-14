"""Offline check of the toast test's wait for the slide-in to end (no Steam needed)."""
import json
import unittest
from unittest import mock

from shared.tests.live import test_theme_menus as menus

A, B = [[10, 700, 300, 60]], [[0, 700, 300, 60]]


def page(*reads):
    pg = mock.Mock()
    pg.eval.side_effect = [json.dumps(r) for r in reads]
    return pg


class WaitPlatesStillTest(unittest.TestCase):
    @mock.patch.object(menus.time, "sleep")
    def test_waits_for_the_same_box_twice_with_nothing_running(self, _):
        pg = page([A, True], [B, True], [B, False])
        self.assertTrue(menus.wait_plates_still(pg, ".plate"))
        self.assertEqual(pg.eval.call_count, 3)

    @mock.patch.object(menus.time, "sleep")
    def test_a_running_animation_is_not_still_even_if_the_box_holds(self, _):
        pg = page([B, True], [B, True], [B, True], [B, False])
        self.assertTrue(menus.wait_plates_still(pg, ".plate"))
        self.assertEqual(pg.eval.call_count, 4)

    @mock.patch.object(menus.time, "sleep")
    def test_no_plate_is_never_still(self, _):
        with mock.patch.object(menus.time, "time", side_effect=[0, 0, 1, 2, 9]):
            pg = page([[], False], [[], False], [[], False])
            self.assertFalse(menus.wait_plates_still(pg, ".plate"))

    def test_the_selector_is_quoted_into_the_script(self):
        pg = page([B, False], [B, False])
        with mock.patch.object(menus.time, "sleep"):
            menus.wait_plates_still(pg, ".a, .b")
        self.assertIn('querySelectorAll(".a, .b")', pg.eval.call_args[0][0])


class WaitPlatesGoneTest(unittest.TestCase):
    @mock.patch.object(menus.time, "sleep")
    def test_returns_once_no_plate_is_left(self, _):
        pg = mock.Mock()
        pg.eval.side_effect = [False, False, True]
        self.assertTrue(menus.wait_plates_gone(pg, ".plate"))
        self.assertEqual(pg.eval.call_count, 3)
        self.assertEqual(pg.eval.call_args[0][0], '!document.querySelector(".plate")')

    @mock.patch.object(menus.time, "sleep")
    def test_gives_up_after_the_timeout(self, _):
        pg = mock.Mock()
        pg.eval.return_value = False
        with mock.patch.object(menus.time, "time", side_effect=[0, 0, 5, 13]):
            self.assertFalse(menus.wait_plates_gone(pg, ".plate"))
        self.assertEqual(pg.eval.call_count, 2)


if __name__ == "__main__":
    unittest.main()

"""Offline check of the live tests' tearDown cleanup (no Steam needed)."""
import unittest
from unittest import mock

from tests.live import base


class RestoreHomeTest(unittest.TestCase):
    def test_all_steps_run_and_error_is_surfaced_when_first_fails(self):
        bp = mock.Mock()
        with mock.patch.object(base.steam, "close_side_menus", side_effect=OSError("boom")), \
                mock.patch.object(base.steam, "navigate") as nav:
            with self.assertRaises(RuntimeError) as ctx:
                base.restore_home(bp)
        self.assertEqual(bp.key.call_args_list, [mock.call("esc")] * 2)
        nav.assert_called_once_with("/library/home")
        self.assertIn("close_side_menus", str(ctx.exception))

    def test_clean_run_raises_nothing(self):
        bp = mock.Mock()
        with mock.patch.object(base.steam, "close_side_menus"), \
                mock.patch.object(base.steam, "navigate") as nav:
            base.restore_home(bp)
        nav.assert_called_once_with("/library/home")


if __name__ == "__main__":
    unittest.main()

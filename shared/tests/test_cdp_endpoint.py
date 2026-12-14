"""cdp.endpoint() and ws_url() (no Steam needed): NIER_CDP picks the debugger, and the
WebSocket goes to that same endpoint, never to the host:port the debugger names."""
import unittest

import shared.tests.helpers  # noqa: F401
from shared.dev.tools import cdp


class EndpointTest(unittest.TestCase):
    def test_default(self):
        self.assertEqual(cdp.endpoint({}), ("127.0.0.1", 8080))

    def test_nier_cdp(self):
        self.assertEqual(cdp.endpoint({"NIER_CDP": "127.0.0.1:18080"}), ("127.0.0.1", 18080))
        self.assertEqual(cdp.endpoint({"NIER_CDP": "steamdeck.lan:8080"}), ("steamdeck.lan", 8080))

    def test_legacy_parts_override(self):
        self.assertEqual(cdp.endpoint({"NIER_CDP": "a:1", "NIER_CDP_PORT": "2"}), ("a", 2))
        self.assertEqual(cdp.endpoint({"NIER_CDP_HOST": "b"}), ("b", 8080))

    def test_bad_value(self):
        for bad in ("18080", "host:", "host:port"):
            with self.assertRaises(ValueError, msg=bad):
                cdp.endpoint({"NIER_CDP": bad})

    def test_ws_url_uses_our_endpoint(self):
        url = "ws://localhost:8080/devtools/page/ABC"
        self.assertEqual(cdp.ws_url(url, "127.0.0.1", 18080), "ws://127.0.0.1:18080/devtools/page/ABC")


if __name__ == "__main__":
    unittest.main()

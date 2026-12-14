"""cdp.Page.call retries narrowly (no Steam needed): a key press or a click is never sent twice,
a timeout is never retried, and only read-only requests are resent after their reply was lost."""
import socket
import unittest

import shared.tests.helpers  # noqa: F401
from shared.dev.tools import cdp


class FakeWS:
    """Stands in for one debugger connection; `fail_send` / `fail_reply` are raised once."""

    def __init__(self, log, fail_send=None, fail_reply=None, stale=False):
        self.log, self.fail_send, self.fail_reply, self._stale = log, fail_send, fail_reply, stale
        self.closed = False

    def stale(self):
        return self._stale

    def send(self, method, **params):
        if self.fail_send:
            raise self.fail_send
        self.log.append(method)
        return 1

    def reply(self, mine):
        if self.fail_reply:
            raise self.fail_reply
        return {"ok": True}

    def call(self, method, **params):
        return self.reply(self.send(method, **params))

    def close(self):
        self.closed = True


def page_with(*sockets):
    """A Page whose successive connections are the given fakes; returns (page, sent, connects)."""
    pg = cdp.Page("x")
    sent, queue, connects = [], list(sockets), []

    def connect():
        ws = queue.pop(0)(sent)
        connects.append(ws)
        return ws
    pg._connect = connect
    return pg, sent, connects


class RetryTest(unittest.TestCase):
    def test_key_never_resent_after_lost_reply(self):
        pg, sent, conns = page_with(lambda log: FakeWS(log, fail_reply=cdp.CDPClosed("x")),
                                    lambda log: FakeWS(log))
        with self.assertRaises(cdp.CDPClosed):
            pg.call("Input.dispatchKeyEvent", type="rawKeyDown")
        self.assertEqual(sent, ["Input.dispatchKeyEvent"])
        self.assertEqual(len(conns), 1)

    def test_key_not_retried_even_if_send_failed(self):
        pg, sent, conns = page_with(lambda log: FakeWS(log, fail_send=BrokenPipeError()),
                                    lambda log: FakeWS(log))
        with self.assertRaises(BrokenPipeError):
            pg.call("Input.dispatchMouseEvent", type="mousePressed")
        self.assertEqual(sent, [])
        self.assertEqual(len(conns), 1)

    def test_timeout_never_retried(self):
        for method in ("Page.captureScreenshot", "Runtime.evaluate"):
            pg, sent, conns = page_with(lambda log: FakeWS(log, fail_reply=TimeoutError()),
                                        lambda log: FakeWS(log))
            with self.assertRaises(TimeoutError):
                pg.call(method)
            self.assertEqual(sent, [method])
            self.assertEqual(len(conns), 1)

    def test_evaluate_not_resent_after_lost_reply(self):
        # Runtime.evaluate can click or launch a game: the first copy may already have run
        pg, sent, _ = page_with(lambda log: FakeWS(log, fail_reply=ConnectionResetError()),
                                lambda log: FakeWS(log))
        with self.assertRaises(ConnectionResetError):
            pg.call("Runtime.evaluate", expression="1")
        self.assertEqual(sent, ["Runtime.evaluate"])

    def test_read_resent_after_connection_error(self):
        pg, sent, conns = page_with(lambda log: FakeWS(log, fail_reply=ConnectionResetError()),
                                    lambda log: FakeWS(log))
        self.assertEqual(pg.call("Page.captureScreenshot"), {"ok": True})
        self.assertEqual(sent, ["Page.captureScreenshot"] * 2)
        self.assertTrue(conns[0].closed)

    def test_failed_send_of_non_input_is_retried(self):
        pg, sent, _ = page_with(lambda log: FakeWS(log, fail_send=BrokenPipeError()),
                                lambda log: FakeWS(log))
        self.assertEqual(pg.call("Runtime.evaluate", expression="1"), {"ok": True})
        self.assertEqual(sent, ["Runtime.evaluate"])

    def test_stale_socket_replaced_before_sending(self):
        pg, sent, conns = page_with(lambda log: FakeWS(log, stale=True), lambda log: FakeWS(log))
        pg._ws = pg._connect()
        pg.call("Input.dispatchKeyEvent", type="rawKeyDown")
        self.assertEqual(sent, ["Input.dispatchKeyEvent"])
        self.assertTrue(conns[0].closed)
        self.assertEqual(len(conns), 2)

    def test_protocol_errors_not_retried(self):
        pg, sent, _ = page_with(lambda log: FakeWS(log, fail_reply=cdp.CDPError("bad")),
                                lambda log: FakeWS(log))
        with self.assertRaises(cdp.CDPError):
            pg.call("Page.captureScreenshot")
        self.assertEqual(sent, ["Page.captureScreenshot"])


class StaleTest(unittest.TestCase):
    def test_stale_detects_closed_peer_without_consuming(self):
        a, b = socket.socketpair()
        ws = object.__new__(cdp._WebSocket)
        ws.sock, ws.rest = a, b""
        try:
            self.assertFalse(ws.stale())
            b.sendall(b"x")
            self.assertFalse(ws.stale())
            self.assertEqual(a.recv(1), b"x")  # peeked, not consumed
            b.close()
            self.assertTrue(ws.stale())
            self.assertEqual(a.gettimeout(), 30)
        finally:
            a.close()


if __name__ == "__main__":
    unittest.main()

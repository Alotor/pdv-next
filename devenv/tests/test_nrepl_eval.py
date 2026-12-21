"""pdv's nREPL client, against a one-connection server on loopback."""

import socket
import subprocess
import sys
import threading
import unittest

from pdv import recipes

SCRIPT = recipes.SCRIPTS / "nrepl-eval"


def bencode(d):
    out = b"d"
    for k, v in sorted(d.items()):
        k = k.encode()
        out += b"%d:%s" % (len(k), k)
        if isinstance(v, list):
            out += b"l" + b"".join(b"%d:%s" % (len(x), x.encode()) for x in v) + b"e"
        else:
            v = v.encode()
            out += b"%d:%s" % (len(v), v)
    return out + b"e"


def serve(answer):
    """A server that accepts one connection, reads the request and calls `answer(conn, request)`."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)

    def run():
        conn, _ = srv.accept()
        with conn:
            request = conn.recv(65536)
            answer(conn, request)
        srv.close()

    threading.Thread(target=run, daemon=True).start()
    return srv.getsockname()[1]


def eval_on(port, code="(+ 1 2)"):
    return subprocess.run([sys.executable, str(SCRIPT), str(port), code],
                          capture_output=True, text=True, timeout=30)


class NreplEvalTest(unittest.TestCase):
    def test_prints_the_value_and_exits_0(self):
        def answer(conn, request):
            msg_id = request.split(b"2:id36:")[1][:36].decode()
            conn.sendall(bencode({"id": msg_id, "value": "3"}))
            conn.sendall(bencode({"id": msg_id, "status": ["done"]}))
        r = eval_on(serve(answer))
        self.assertEqual((r.returncode, r.stdout), (0, "3\n"), r.stderr)

    def test_a_connection_dropped_mid_evaluation_exits_2(self):
        # As a server that dies during a long compile: no traceback, the "try again" status.
        r = eval_on(serve(lambda conn, request: None))
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("ended before the evaluation did", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_no_server_exits_2(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        port = srv.getsockname()[1]
        srv.close()
        self.assertEqual(eval_on(port).returncode, 2)


if __name__ == "__main__":
    unittest.main()

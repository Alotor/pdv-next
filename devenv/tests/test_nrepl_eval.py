"""pdv's nREPL client, against a one-connection server on loopback."""

import shutil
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

    def test_follow_writes_the_result_and_prints_later_compiles(self):
        # shadow-cljs sends a build's later compiles to the connection that started its watch.
        import tempfile
        from pathlib import Path

        def answer(conn, request):
            msg_id = request.split(b"2:id36:")[1][:36].decode()
            conn.sendall(bencode({"id": msg_id, "err": "[:storybook] Build completed. (1 files)\n"}))
            conn.sendall(bencode({"id": msg_id, "value": ":ok"}))
            conn.sendall(bencode({"id": msg_id, "status": ["done"]}))
            conn.sendall(bencode({"id": msg_id, "err": "[:storybook] Build failure:\n"}))

        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory)
        result = directory / "result"
        r = subprocess.run([sys.executable, str(SCRIPT), "--follow", str(result), str(serve(answer)), "(x)"],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(result.read_text(), "0\n:ok\n[:storybook] Build completed. (1 files)\n:ok\n")
        self.assertIn("[:storybook] Build failure:", r.stderr)
        self.assertIn("closed the connection", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_the_value_has_its_own_line_whatever_comes_after_it(self):
        import tempfile
        from pathlib import Path

        def answer(conn, request):
            msg_id = request.split(b"2:id36:")[1][:36].decode()
            conn.sendall(bencode({"id": msg_id, "err": "[:storybook] Compiling ...\n"}))
            conn.sendall(bencode({"id": msg_id, "value": ":ok"}))
            conn.sendall(bencode({"id": msg_id, "out": "flushed late\n"}))
            conn.sendall(bencode({"id": msg_id, "status": ["done"]}))

        directory = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, directory)
        result = directory / "result"
        subprocess.run([sys.executable, str(SCRIPT), "--follow", str(result), str(serve(answer)), "(x)"],
                       capture_output=True, text=True, timeout=30)
        self.assertEqual(result.read_text().splitlines()[:2], ["0", ":ok"])

    def test_no_server_exits_2(self):
        srv = socket.socket()
        srv.bind(("127.0.0.1", 0))
        port = srv.getsockname()[1]
        srv.close()
        self.assertEqual(eval_on(port).returncode, 2)


if __name__ == "__main__":
    unittest.main()

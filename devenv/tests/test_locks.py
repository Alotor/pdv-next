import tempfile
import threading
import unittest
from pathlib import Path

from pdv import locks


class ServiceLockTest(unittest.TestCase):
    def test_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp)
            order = []
            ready = threading.Event()
            release = threading.Event()

            def holder():
                with locks.service_lock(source, "backend"):
                    order.append("hold")
                    ready.set()
                    release.wait(2)
                    order.append("done")

            t = threading.Thread(target=holder)
            t.start()
            self.assertTrue(ready.wait(2))
            blocked = threading.Event()

            def waiter():
                blocked.set()
                with locks.service_lock(source, "backend"):
                    order.append("second")

            w = threading.Thread(target=waiter)
            w.start()
            self.assertTrue(blocked.wait(2))
            # Still holding: second must not have entered.
            self.assertNotIn("second", order)
            release.set()
            t.join(2)
            w.join(2)
            self.assertEqual(order, ["hold", "done", "second"])


if __name__ == "__main__":
    unittest.main()

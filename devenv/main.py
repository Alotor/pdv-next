"""Entry point the launcher runs: `python3 devenv/main.py ARGS`."""

import os
import sys

if sys.version_info < (3, 11):
    sys.exit("pdv needs Python 3.11 or newer; this is Python {}.{}.".format(*sys.version_info[:2]))

from pdv.cli import main  # noqa: E402

sys.exit(main(sys.argv[1:], os.environ))

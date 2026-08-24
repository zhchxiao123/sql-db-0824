"""Run-able entry point: ``python -m sqllogictest <corpus...>``.

This is acceptance point (b): a documented, repository-root launchable
sqllogictest driver entry.  From the repo root:

    python -m sqllogictest corpus/

runs every ``*.test`` file under ``corpus/`` and prints a PASS/FAIL per case.
See docs/architecture.md §"sqllogictest runner".
"""

import sys

from .runner import main

if __name__ == "__main__":
    sys.exit(main())
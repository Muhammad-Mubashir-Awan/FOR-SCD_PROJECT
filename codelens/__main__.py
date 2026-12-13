"""Allow ``python -m codelens``."""

import sys

from codelens.cli.main import main

if __name__ == "__main__":
    sys.exit(main())

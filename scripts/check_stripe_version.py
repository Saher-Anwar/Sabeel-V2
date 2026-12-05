"""Fails when STRIPE_VERSION differs from the SDK's built-in API version.

Design reference: 06 §5, 03 D-2. Placeholder: not implemented yet.
"""

import sys


def main() -> int:
    sys.stderr.write("check_stripe_version.py: not implemented yet\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

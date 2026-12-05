"""Unit-level smoke test: the whole package tree of 06 §1 imports on Python 3.14."""

import importlib
import pkgutil

import app

# Builds the app at import, so it needs the SABEEL_* environment (see test_entrypoints).
NEEDS_ENVIRONMENT = {"app.entrypoints.api"}


def test_every_module_of_the_package_tree_imports() -> None:
    names = [m.name for m in pkgutil.walk_packages(app.__path__, "app.")]
    assert len(names) > 80  # the 06 §1 tree, as placeholders
    for name in names:
        if name not in NEEDS_ENVIRONMENT:
            importlib.import_module(name)

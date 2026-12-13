"""Shared fixtures: a tiny sample project written to a temp folder."""

import textwrap
from pathlib import Path

import pytest

SHOP = '''
"""Shop module."""
import os
from pkg.util import helper


class Animal:
    def speak(self):
        return "..."


class Dog(Animal):
    def __init__(self, owner: "Owner"):
        self.owner = owner
        self.tail = Tail()

    def speak(self):
        if self.owner and self.tail:
            return "woof"
        return "..."


class Owner:
    name = "x"


class Tail:
    pass


def total(items, tax):
    subtotal = 0
    for item in items:
        subtotal += item * 2
    rate = tax / 100
    result = subtotal * (1 + rate)
    return result
'''

UTIL = """
def helper(a, b):
    x = a + b
    y = x * 2
    z = y - 1
    w = z + 3
    return w


def helper_copy(a, b):
    x = a + b
    y = x * 2
    z = y - 1
    w = z + 3
    return w
"""


@pytest.fixture
def sample(tmp_path: Path) -> Path:
    """Project with a package, inheritance, duplicates and a broken file."""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "util.py").write_text(textwrap.dedent(UTIL))
    (tmp_path / "shop.py").write_text(textwrap.dedent(SHOP))
    (tmp_path / "broken.py").write_text("def oops(:\n")
    (tmp_path / "venv").mkdir()
    (tmp_path / "venv" / "ignored.py").write_text("x = 1\n")
    return tmp_path

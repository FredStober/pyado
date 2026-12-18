"""The export rule: ``pyado`` re-exports the OOP layer, never a raw function."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import inspect

import pyado
from pyado import oop, raw


def test_no_raw_function_is_exported_from_the_top_level() -> None:
    """Raw functions are reached as ``pyado.raw.<name>`` only."""
    functions = [
        name
        for name in pyado.__all__
        if inspect.isfunction(getattr(pyado, name)) and name in raw.__all__
    ]
    assert functions == []


def test_every_oop_name_is_exported_from_the_top_level() -> None:
    """Everything in ``pyado.oop`` is also in ``pyado``."""
    assert set(oop.__all__) <= set(pyado.__all__)


def test_every_top_level_name_resolves() -> None:
    """``__all__`` lists no name that is missing."""
    assert all(hasattr(pyado, name) for name in pyado.__all__)

#!/usr/bin/env python
"""Sphinx configuration."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

project = "Pythonic Azure DevOps Interface"
author = "Fred Stober"
copyright = "2023, Fred Stober"  # ruff: ignore[builtin-variable-shadowing]
extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "myst_parser",
]
autodoc_typehints = "description"
myst_heading_anchors = 4
# Hand-written fragments that scripts/gen_agent_md.py copies into docs/AGENT.md.
exclude_patterns = ["_build", "_agent_src"]
html_theme = "furo"

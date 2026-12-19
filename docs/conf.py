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
    "sphinxcontrib.mermaid",
    "sphinx_copybutton",
    "sphinx_design",
]
autodoc_typehints = "description"
# `AgentPool` is documented under both `pyado.oop.pipelines` and its defining
# module; pin the short name used in `pyado_agent` annotations to the latter.
autodoc_type_aliases = {"AgentPool": "pyado.oop.pipelines.agent.AgentPool"}
myst_heading_anchors = 4
# ```mermaid fences become diagrams; colon fences (:::{note}) and definition
# lists are enabled for the guides.
myst_fence_as_directive = ["mermaid"]
myst_enable_extensions = ["colon_fence", "deflist", "attrs_inline"]
mermaid_version = "11"
copybutton_prompt_text = r">>> |\.\.\. |\$ "
copybutton_prompt_is_regexp = True
# Hand-written fragments that scripts/gen_agent_md.py copies into docs/AGENT.md.
exclude_patterns = ["_build", "_agent_src"]
html_theme = "furo"

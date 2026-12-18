"""A response model must tolerate fields it does not know (newer API versions)."""
# Copyright (c) 2023, Fred Stober
# SPDX-License-Identifier: MIT

import pytest
from pydantic import BaseModel

from pyado import raw
from pyado.raw._core import AdoBaseModel

_MODELS = sorted(
    (
        obj
        for obj in vars(raw).values()
        if isinstance(obj, type)
        and issubclass(obj, AdoBaseModel)
        and obj is not AdoBaseModel
    ),
    key=lambda model: model.__name__,
)


def test_there_are_models_to_check() -> None:
    """The scan finds the public models."""
    assert len(_MODELS) > 100


@pytest.mark.parametrize("model", _MODELS, ids=lambda m: m.__name__)
def test_no_model_forbids_extra_fields(model: type[BaseModel]) -> None:
    """``extra="forbid"`` would make a newer server break the whole response."""
    assert model.model_config.get("extra") != "forbid"

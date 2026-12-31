"""Unit tests for clamp_int."""

import pytest

from utils.validators import clamp_int


def test_clamp_int_bounds() -> None:
    assert clamp_int(5, 1, 10) == 5
    assert clamp_int(-3, 1, 10) == 1
    assert clamp_int(99, 1, 10) == 10
    with pytest.raises(ValueError):
        clamp_int(5, 10, 1)

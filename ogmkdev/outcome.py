"""Failures as return values, without classes that carry state.

A function that can fail for an expected reason returns either its value or a Failure. A Failure is a str subclass
without attributes: its text is the reason. A caller tests the result with isinstance(result, Failure) before it uses
the value. Nothing returns None, and nothing raises for an expected bad input.
"""

from __future__ import annotations

from typing import Callable, TypeVar, Union

from .kit import Failure, failed  # noqa: F401  (the one Failure of the program lives in the kit package: kits return it too)

T = TypeVar("T")
U = TypeVar("U")


def then(result: Union[T, Failure], function: Callable[[T], U]) -> Union[U, Failure]:
    """Applies the function to a value; a failure passes through unchanged."""
    if isinstance(result, Failure):
        return result
    return function(result)

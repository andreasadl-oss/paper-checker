"""Errors that mean "the input is wrong", as opposed to "the numbers are",
and the input readers built on them: `whole_number`, the check every count
and df goes through, and `exact`, for a number the user declares or reads
off a figure."""

from fractions import Fraction

__all__ = ["InputError", "exact", "whole_number"]


class InputError(ValueError):
    """Incomplete, malformed or contradictory input.

    Raised before any check logic runs. The message is written for the
    person who typed the input, so the CLI shows it as is.
    """


def whole_number(value: object, name: str, *, minimum: int, what: str = "", why: str = "") -> int:
    """`value` if it is a whole number of at least `minimum`; else an input error.

    A bool is refused, though Python counts it as an int: `True` is not a
    count a paper prints. The messages read "{name} must be a whole number,
    got ..." and "{name} [is {what} and] must be at least {minimum} [{why}],
    got ..." ("must not be negative" for a minimum of 0). Whole numbers
    typed as text are the CLI's to parse, not this helper's.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise InputError(f"{name} must be a whole number, got {value!r}")
    if value < minimum:
        rule = "must not be negative" if minimum == 0 else f"must be at least {minimum}"
        role = f" is {what} and" if what else ""
        reason = f" {why}" if why else ""
        raise InputError(f"{name}{role} {rule}{reason}, got {value}")
    return value


def exact(value: object, name: str) -> Fraction:
    """A number read exactly: text ("0.203", "1/5"), an int, a Fraction, or
    a float (read as its shortest decimal text, as TOML writes it)."""
    if isinstance(value, bool):
        raise InputError(f"{name} must be a number, got {value!r}")
    try:
        if isinstance(value, float):
            return Fraction(repr(value))
        if isinstance(value, (int, Fraction)):
            return Fraction(value)
        if isinstance(value, str):
            return Fraction(value.strip().replace("−", "-"))
    except (ValueError, ZeroDivisionError):
        pass
    raise InputError(f"{name} must be a number such as 0.25, got {value!r}")

"""Errors that mean "the input is wrong", as opposed to "the numbers are"."""


class InputError(ValueError):
    """Incomplete, malformed or contradictory input.

    Raised before any check logic runs. The message is written for the
    person who typed the input, so the CLI shows it as is.
    """

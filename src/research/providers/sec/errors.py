"""Safe generic failures never include source input or transport exceptions."""


class SecError(ValueError):
    """SEC source, transport or cache failure."""

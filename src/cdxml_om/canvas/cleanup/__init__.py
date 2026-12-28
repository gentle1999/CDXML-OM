"""Layout on creation or explicit selection. Never run on read or export."""


def validate_cleanup(value: object) -> None:
    """A truthy string such as 'false' must never silently discard input poses."""
    if not isinstance(value, bool):
        raise TypeError("clean_up must be a boolean")

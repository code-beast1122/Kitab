"""Shared bits for every ingest handler."""


class IngestError(Exception):
    """A source could not be read; the router turns this into a 400."""


# What every handler returns: [(page_number_or_None, text), ...]
Pages = list[tuple[int | None, str]]

"""The one error the source adapters raise when an outside service cannot answer."""


class SourceFailed(Exception):
    """An outside service timed out, refused the call or gave an answer Layover cannot read.

    The adapter's caller turns this into an Unavailable label, never into an empty result
    (decision 0011 rule 4). The message names the kind of failure only, never the answer's text.
    """

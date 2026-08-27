"""Which spans of a message no transform is allowed to touch.

This lived inside uwuify.py while there was only one transform. It is its own
module now because every style needs it and none of them should reimplement
it: a URL with an "l" in it stops resolving, a mangled `<@1234>` stops being a
mention, and a custom emoji is really `<:name:id>`. Rewrite any of those and
the repost is visibly broken rather than funny.
"""

import re

# Spans that pass through untouched. Order matters inside the alternation:
# fenced blocks must win over inline code, or ``` gets eaten as two inline
# spans and the fence markers survive into the output.
PROTECTED = re.compile(
    r"""
      ```.*?```                 # fenced code block
    | `[^`\n]+`                 # inline code
    | <a?:\w+:\d+>              # custom emoji (animated or not)
    | <(?:@[!&]?|\#)\d+>        # user, role and channel mentions
    | <t:\d+(?::[tTdDfFR])?>    # timestamps
    | https?://\S+              # bare links
    | <https?://\S+>            # links in no-embed brackets
    | :[a-z0-9_+-]+:            # :shortcode: emoji
    """,
    re.DOTALL | re.VERBOSE | re.IGNORECASE,
)


def apply_outside_protected(text, transform):
    """Run `transform` over everything in `text` that is not protected markup.

    `transform` is called once per unprotected span, in order, so a transform
    that carries state (a random number generator, say) sees the message
    left to right exactly as written.
    """
    if not text:
        return text

    out = []
    cursor = 0
    for match in PROTECTED.finditer(text):
        out.append(transform(text[cursor:match.start()]))
        out.append(match.group(0))
        cursor = match.end()
    out.append(transform(text[cursor:]))
    return "".join(out)

"""
The app's own files as they are sent, lighter than as they are written (DECISIONS.md D279).

The stylesheet is written for people: every rule says which decision it serves, so about a
seventh of its bytes are comments. It is sent without them and without the spaces a browser
does not need, as the stylesheet the pages name; the file in the repository stays as written.
Nothing else is changed: no rule is moved, merged or renamed, so what is sent draws exactly
what is written (the test compares the two rule by rule).
"""

from __future__ import annotations

_TIGHT = frozenset("{};")  # no space is needed on either side of these


def minify_css(text: str) -> str:
    """`text` without comments, each run of white space one space, and none beside `{`, `}`
    or `;`; strings kept as they are. Spaces elsewhere stay: in a selector a space is a
    combinator (`.a :hover` is not `.a:hover`), in a value it separates terms."""
    out: list[str] = []
    i, n = 0, len(text)

    def last() -> str:
        return out[-1] if out else ""

    while i < n:
        ch = text[i]
        if ch in "\"'":  # a string, kept whole, its escapes too
            j = i + 1
            while j < n and text[j] != ch:
                j += 2 if text[j] == "\\" else 1
            out.append(text[i : j + 1])
            i = j + 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end < 0 else end + 2
            if last() and not last().isspace() and last()[-1:] not in _TIGHT:
                out.append(" ")  # a comment between two words still parts them
            continue
        if ch.isspace():
            while i < n and text[i].isspace():
                i += 1
            if out and not last().isspace() and last()[-1:] not in _TIGHT:
                out.append(" ")
            continue
        if ch in _TIGHT and last() == " ":
            out.pop()
        if ch == "}" and last() == ";":
            out.pop()  # the last declaration needs no semicolon
        out.append(ch)
        i += 1
    return "".join(out).strip()

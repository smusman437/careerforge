from __future__ import annotations


def to_markdown(text: str) -> bytes:
    return (text.rstrip() + "\n").encode("utf-8")

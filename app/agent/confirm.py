"""Is this message a plain "yes"? If in doubt the answer is no, and the LLM reads it instead."""

import re

# Every word of the message must be in this list, so "yes but...", "no", "not yet" and
# "yes make it two" all fail without having to list them.
FILLER = set(
    "yes yeah yep yup y ok okay sure please pls confirm confirmed place it the this my order go "
    "ahead now thanks thank you haan han ha ji kar do de dijiye karo".split()
)
STRONG = {"yes", "yeah", "yep", "yup", "y", "confirm", "confirmed", "haan", "han", "ha"}
PHRASES = ("place it", "place the order", "place order", "go ahead", "order it", "kar do", "kar de")


def is_clear_yes(text: str) -> bool:
    if "?" in text or len(text) > 60:
        return False
    cleaned = " ".join(re.sub(r"[.,!'’\-]", " ", text.lower()).split())
    words = cleaned.split()
    if not words or any(word not in FILLER for word in words):
        return False
    return bool(STRONG & set(words)) or any(phrase in cleaned for phrase in PHRASES)

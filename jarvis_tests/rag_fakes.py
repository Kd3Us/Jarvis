"""Test double for the RAG: a fake embedder, no model download, no network."""

import hashlib
import math
import re

DIM = 256


def fake_embed(texts: list[str]) -> list[list[float]]:
    """Bag of words hashed into a fixed-size vector, then normalised."""
    vectors = []
    for text in texts:
        vector = [0.0] * DIM
        for word in re.findall(r"\w+", text.lower()):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        vectors.append([v / norm for v in vector])
    return vectors

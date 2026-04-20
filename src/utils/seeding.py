from __future__ import annotations

import hashlib
import random


def derive_seed(base_seed: int, namespace: str, offset: int = 0) -> int:
    payload = f"{base_seed}:{namespace}:{offset}".encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:8], "big") & 0xFFFFFFFF


def build_rng(base_seed: int, namespace: str, offset: int = 0) -> random.Random:
    return random.Random(derive_seed(base_seed, namespace, offset))

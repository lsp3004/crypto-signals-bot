import hashlib
import json
from typing import Any


def compute_hash(data: Any) -> str:
    """Compute SHA-256 hash of any JSON-serialisable object."""
    serialised = json.dumps(data, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(serialised.encode("utf-8")).hexdigest()


def is_duplicate(existing_hashes: set[str], new_hash: str) -> bool:
    """Return True if the hash already exists in the set."""
    return new_hash in existing_hashes

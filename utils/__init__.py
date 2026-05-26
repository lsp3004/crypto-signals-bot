from .logger import get_logger
from .dedup import compute_hash, is_duplicate

__all__ = ["get_logger", "compute_hash", "is_duplicate"]

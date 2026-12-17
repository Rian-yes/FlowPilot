import hashlib
import json
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

class DiffEngine:
    """
    Computes semantic differences between extracted payloads.
    Distinguishes between genuine state updates and noisy/volatile changes.
    """

    @staticmethod
    def compute_hash(data: Any) -> str:
        serialized = json.dumps(data, sort_keys=True, default=str)
        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    @staticmethod
    def detect_changes(
        old_data: Optional[Dict[str, Any]],
        new_data: Dict[str, Any],
        ignored_fields: Optional[List[str]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Compares old and new dictionary states.
        Returns a dictionary of changed fields:
        {
            "field_name": {"old": ..., "new": ...}
        }
        """
        if old_data is None:
            return {k: {"old": None, "new": v} for k, v in new_data.items() if v is not None}

        ignored = set(ignored_fields or [])
        changes: Dict[str, Dict[str, Any]] = {}

        all_keys = set(old_data.keys()).union(set(new_data.keys()))
        for key in all_keys:
            if key in ignored:
                continue

            old_val = old_data.get(key)
            new_val = new_data.get(key)

            if old_val != new_val:
                changes[key] = {
                    "old": old_val,
                    "new": new_val,
                }

        return changes

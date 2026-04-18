import time
from collections import OrderedDict
from threading import Lock
from typing import Any, Optional


class TTLCache:
    def __init__(self, max_size: int, ttl_seconds: int):
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._values: OrderedDict[str, tuple[Any, float]] = OrderedDict()
        self._lock = Lock()

    def get(self, key: str) -> Optional[Any]:
        now = time.time()
        with self._lock:
            value = self._values.get(key)
            if not value:
                return None

            payload, expires_at = value
            if expires_at < now:
                self._values.pop(key, None)
                return None

            self._values.move_to_end(key)
            return payload

    def set(self, key: str, value: Any) -> None:
        expires_at = time.time() + self.ttl_seconds
        with self._lock:
            self._values[key] = (value, expires_at)
            self._values.move_to_end(key)
            while len(self._values) > self.max_size:
                self._values.popitem(last=False)

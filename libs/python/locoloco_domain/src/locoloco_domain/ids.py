import os
import threading
import time
import uuid

_lock = threading.Lock()
_last_ms = 0
_sequence = 0


def uuid7() -> uuid.UUID:
    global _last_ms, _sequence

    with _lock:
        now_ms = int(time.time() * 1000)
        if now_ms <= _last_ms:
            _sequence = (_sequence + 1) & 0xFFF
            if _sequence == 0:
                now_ms = _last_ms + 1
        else:
            _sequence = int.from_bytes(os.urandom(2), "big") & 0xFFF
        _last_ms = now_ms

    rand_b = int.from_bytes(os.urandom(8), "big") & ((1 << 62) - 1)
    value = (
        ((now_ms & ((1 << 48) - 1)) << 80) | (0x7 << 76) | (_sequence << 64) | (0b10 << 62) | rand_b
    )
    return uuid.UUID(int=value)

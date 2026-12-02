from collections import defaultdict, deque
import time
from fastapi import HTTPException, Request

_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def rate_limit(max_requests: int = 30, window_seconds: int = 60):
    """Lightweight sliding-window rate limiter dependency per client IP."""

    def _dependency(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        key = f"{request.url.path}:{client_ip}"
        now = time.monotonic()
        bucket = _RATE_BUCKETS[key]
        while bucket and now - bucket[0] > window_seconds:
            bucket.popleft()
        if len(bucket) >= max_requests:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded. Please wait before sending more requests.",
            )
        bucket.append(now)

    return _dependency

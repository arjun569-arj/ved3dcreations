from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import Request
from fastapi.responses import JSONResponse
import time
from typing import Dict, List, Tuple

# (max requests, window seconds) per client IP for abuse-prone endpoints.
DEFAULT_LIMITS: Dict[str, Tuple[int, int]] = {
    "/api/auth/login": (10, 60),
    "/api/auth/register": (5, 60),
    "/api/auth/forgot-password": (5, 300),
    "/api/auth/reset-password": (10, 300),
    "/api/upload": (30, 60),
    "/api/contact": (5, 300),
    "/api/subscribe": (10, 300),
    "/api/referral/send": (10, 300),
    "/api/orders/create-razorpay-order": (20, 60),
    "/api/designs": (20, 300),
    "/api/coupons/validate": (20, 60),  # stops guessing codes
}


def client_ip(request: Request) -> str:
    """Real client IP behind Render's proxy. The proxy appends the address it saw as the
    last X-Forwarded-For entry; earlier entries are client-supplied and can be forged."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        last = forwarded.split(",")[-1].strip()
        if last:
            return last
    return request.client.host if request.client else "unknown"


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, limits: Dict[str, Tuple[int, int]] = None):
        super().__init__(app)
        self.limits = limits or DEFAULT_LIMITS
        self.requests: Dict[Tuple[str, str], List[float]] = {}
        self._last_sweep = time.time()

    def _sweep(self, now: float):
        # Drop idle buckets so memory doesn't grow forever.
        if now - self._last_sweep < 300:
            return
        self._last_sweep = now
        longest = max(w for _, w in self.limits.values())
        self.requests = {k: v for k, v in self.requests.items() if v and now - v[-1] < longest}

    async def dispatch(self, request: Request, call_next):
        path = request.url.path.rstrip("/") or "/"
        limit = self.limits.get(path)
        if limit and request.method != "OPTIONS":
            max_requests, window = limit
            now = time.time()
            self._sweep(now)
            key = (client_ip(request), path)
            recent = [t for t in self.requests.get(key, []) if now - t < window]
            if len(recent) >= max_requests:
                self.requests[key] = recent
                return JSONResponse(status_code=429, content={"detail": "Too many requests. Please try again later."})
            recent.append(now)
            self.requests[key] = recent
        return await call_next(request)

from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import Request
from fastapi.responses import JSONResponse
import time
from typing import List, Dict

class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_requests: int = 5, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests: Dict[str, List[float]] = {}

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        limited_paths = {
            "/api/auth/login",
            "/api/auth/register",
            "/api/auth/forgot-password",
            "/api/login",
            "/api/register",
            "/api/forgot-password",
            "/api/upload",
        }
        if path in limited_paths:
            client_ip = request.client.host if request.client else "unknown"
            now = time.time()
            
            if client_ip != "unknown":
                if client_ip not in self.requests:
                    self.requests[client_ip] = []
                
                # Clean old requests
                self.requests[client_ip] = [req_time for req_time in self.requests[client_ip] if now - req_time < self.window_seconds]
                
                if len(self.requests[client_ip]) >= self.max_requests:
                    return JSONResponse(
                        status_code=429,
                        content={"detail": "Too many requests. Please try again later."}
                    )
                
                self.requests[client_ip].append(now)
            
        return await call_next(request)

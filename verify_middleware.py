from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

class M1(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        print("M1 Request")
        response = await call_next(request)
        print("M1 Response")
        return response

class M2(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        print("M2 Request")
        response = await call_next(request)
        print("M2 Response")
        return response

app = FastAPI()
app.add_middleware(M1)
app.add_middleware(M2)

@app.get("/")
async def root():
    return {"msg": "hello"}

if __name__ == "__main__":
    import uvicorn
    from multiprocessing import Process
    import time
    import requests

    def run_server():
        uvicorn.run(app, host="127.0.0.1", port=8001)

    p = Process(target=run_server)
    p.start()
    time.sleep(2)
    try:
        requests.get("http://127.0.0.1:8001/")
    finally:
        p.terminate()

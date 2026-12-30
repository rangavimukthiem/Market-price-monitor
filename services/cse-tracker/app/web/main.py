import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from .routes_admin import router as admin_router
from .routes_user import router as user_router

BASE = Path(__file__).resolve().parents[2]
secret = os.getenv("SESSION_SECRET", "")
if len(secret) < 32:
    raise RuntimeError("SESSION_SECRET must be set to at least 32 characters")

app = FastAPI(title="EKAFY CSE Portal", docs_url=None, redoc_url=None)
app.add_middleware(SessionMiddleware, secret_key=secret, session_cookie="ekafy_cse_session",
                   same_site="lax", https_only=os.getenv("COOKIE_SECURE", "true").lower() == "true",
                   max_age=60 * 60 * 12)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
app.include_router(user_router)
app.include_router(admin_router)


@app.get("/health")
def health():
    return {"status": "ok"}

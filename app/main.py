import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Depends
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.core.config import settings
from app.core.security import NotAuthenticated
from app.core.csrf import verify_csrf
from app.services import tts
from app.routers import accounts, dashboard, audio, ivr, voice, voice_admin, calls, voicemail, conference

@asynccontextmanager
async def lifespan(app: FastAPI):
    # In the background, so the server starts at once; calls before it finishes just wait a bit longer.
    warm_up = asyncio.create_task(tts.warm_up()) if settings.VOICE_LANGUAGE.lower() != "en" else None
    yield
    if warm_up:
        warm_up.cancel()


app = FastAPI(title="VoicePortal", lifespan=lifespan)

app.add_middleware(SessionMiddleware, secret_key=settings.SECRET_KEY)

app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.middleware("http")
async def voice_prompts_language(request: Request, call_next):
    """VOICE_LANGUAGE other than "en": voice FlexML <Say> text with our own TTS (app/services/tts.py)."""
    response = await call_next(request)
    if (
        settings.VOICE_LANGUAGE.lower() == "en"
        or not request.url.path.startswith("/voice/")
        or not response.headers.get("content-type", "").startswith("text/xml")
    ):
        return response
    body = b"".join([chunk async for chunk in response.body_iterator])
    xml = await tts.say_to_play(body.decode("utf-8"), str(request.base_url).rstrip("/"))
    headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
    return Response(content=xml, status_code=response.status_code, headers=headers, media_type="text/xml")


@app.exception_handler(NotAuthenticated)
async def _redirect_to_login(request: Request, exc: NotAuthenticated):
    return RedirectResponse("/accounts/login/", status_code=303)


# Routers with user-facing forms get CSRF protection.
csrf = [Depends(verify_csrf)]
app.include_router(accounts.router, dependencies=csrf)
app.include_router(audio.router, dependencies=csrf)
app.include_router(ivr.router, dependencies=csrf)
app.include_router(voicemail.router, dependencies=csrf)
app.include_router(conference.router, dependencies=csrf)

# No CSRF: dashboard is read-only; voice/calls are public provider webhooks.
app.include_router(dashboard.router)
app.include_router(voice.router)
app.include_router(voice_admin.router)
app.include_router(calls.router)


@app.get("/health")
def health():
    return {"status": "ok"}

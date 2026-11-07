from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.lifespan import lifespan
from app.routers import auth, events, files, policies, settings_api, streamers, system, tasks, uploads

app = FastAPI(title="Live Admin API", version="0.2.0", lifespan=lifespan)

settings = get_settings()
origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(streamers.router)
app.include_router(tasks.router)
app.include_router(files.router)
app.include_router(events.router)
app.include_router(uploads.router)
app.include_router(system.router)
app.include_router(policies.router)
app.include_router(settings_api.router)


@app.get("/health")
async def health():
    return {"status": "ok"}

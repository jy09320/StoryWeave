from contextlib import asynccontextmanager
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import (
    ai, auth, canon, chapters, character_chat, characters, project_asset_ai, project_settings, projects,
    reading, runtime_settings, story_graph,
)
from app.core.config import settings
from app.core.error_handlers import register_exception_handlers
from app.core.init_db import init_db
from app.services.reading_jobs import workers


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    async with workers():
        yield


app = FastAPI(title="Ouki（偶记） - AI 长篇小说写作平台", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(canon.router, prefix="/api/canon", tags=["canon"])
app.include_router(reading.router, prefix="/api/reading", tags=["reading"])
app.include_router(story_graph.router, prefix="/api/projects", tags=["story-graph"])
app.include_router(projects.router, prefix="/api/projects", tags=["projects"])
app.include_router(project_settings.router, prefix="/api/projects", tags=["project-settings"])
app.include_router(project_asset_ai.router, prefix="/api/projects", tags=["project-asset-ai"])
app.include_router(chapters.router, prefix="/api/chapters", tags=["chapters"])
app.include_router(characters.router, prefix="/api/characters", tags=["characters"])
app.include_router(character_chat.router, prefix="/api/characters", tags=["character-chat"])
app.include_router(ai.router, prefix="/api/ai", tags=["ai"])
app.include_router(runtime_settings.router, prefix="/api/ai", tags=["ai-runtime-settings"])


@app.get("/api/health")
async def health_check():
    return {"status": "ok"}


# Static file serving (portraits, etc.)
os.makedirs("data/portraits", exist_ok=True)
app.mount("/static", StaticFiles(directory="data"), name="static")

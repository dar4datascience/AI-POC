from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import adk, arena, crewai, eval, health, langgraph, openrouter

settings = get_settings()

app = FastAPI(title=settings.app_name)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api")
app.include_router(openrouter.router, prefix="/api")
app.include_router(crewai.router, prefix="/api")
app.include_router(langgraph.router, prefix="/api")
app.include_router(adk.router, prefix="/api")
app.include_router(arena.router, prefix="/api")
app.include_router(eval.router, prefix="/api")

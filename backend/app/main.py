from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.api.auth import router as auth_router
from app.api.evaluation import router as evaluation_router
from app.api.commerce import router as commerce_router
from app.mcp.server import mcp, mcp_app
from app.api.genie import router as genie_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp.session_manager.run():
        yield

app = FastAPI(
    title="Twiggy Genie API",
    description="Food ordering API and MCP-powered Genie",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(auth_router)
app.include_router(evaluation_router)
app.include_router(commerce_router)
app.include_router(genie_router)
app.mount("/mcp", mcp_app)

@app.get("/")
def root():
    return {"message": "Twiggy Genie API is running"}


@app.get("/health")
def health():
    return {"status": "healthy"}

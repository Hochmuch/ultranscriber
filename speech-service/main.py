from fastapi import FastAPI
from routers import router

app = FastAPI()

@app.get("/health")
async def health_check():
    """Health check endpoint for container orchestration"""
    return {"status": "healthy", "service": "speech-service"}

app.include_router(router, prefix="/api/v1")
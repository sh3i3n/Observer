from fastapi import FastAPI, HTTPException
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from server.auth import router as auth_router
from server.database import database_ready
from server.routes.projects import router as projects_router
from server.routes.sources import router as sources_router

app = FastAPI(title="Observer", version="0.1.0")
app.include_router(auth_router)
app.include_router(projects_router)
app.include_router(sources_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    # FastAPI's default validation response may echo a password.
    if request.url.path == "/login":
        return JSONResponse(status_code=422, content={"detail": "Invalid username or password format"})
    return await request_validation_exception_handler(request, exc)


@app.get("/")
def root():
    return {"message": f"Welcome to {app.title}"}


@app.get("/health")
def health():
    return {
        "status": "online",
        "version": app.version,
        "name": app.title
    }


@app.get("/health/db")
def database_health():
    if not database_ready():
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"database": "PostgreSQL", "status": "ready"}


@app.get("/info")
def info():
    return {
        "project": app.title,
        "developers": 2,
        "language": "Python",
        "database": "PostgreSQL",
        "development": True
    }


@app.get("/hello/{name}")
def hello(name: str):
    return {
        "message": f"Hello, {name}!"
    }
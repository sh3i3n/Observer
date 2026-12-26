from fastapi import FastAPI

app = FastAPI(title="Observer", version="0.1.0")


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
import uvicorn

from app.core.config import get_settings

settings = get_settings()
uvicorn.run("app.main:app", host=settings.host, port=settings.port)

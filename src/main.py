from fastapi import FastAPI

from .modules.index import router

app = FastAPI()
app.include_router(router)

from fastapi import FastAPI
import uvicorn

from .modules.index import router
from .shared.config.server import get_server_port

app = FastAPI()
app.include_router(router)


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=get_server_port())

"""Dawai Saathi ASGI entry point and loopback development launcher."""
import os

import dawai

if __name__ == "__main__":
    os.environ.setdefault("DAWAI_DEMO", "1")
    os.environ.setdefault("DAWAI_SECURE_COOKIE", "0")

from dawai.server import app

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)

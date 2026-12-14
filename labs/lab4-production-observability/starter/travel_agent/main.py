"""Cloud Run HTTP entrypoint serving the hardened ADK Web UI & REST API for travel_agent."""

import logging
import os
import uvicorn
from google.adk.cli.fast_api import get_fast_api_app

logging.basicConfig(level=logging.INFO)

AGENT_DIR = os.path.dirname(os.path.abspath(__file__))

# `gcloud run services proxy` serves the UI at http://localhost:<port>, but the
# request reaches Cloud Run with the *.run.app Host header. ADK's origin check
# then rejects the browser's module-script loads (403 "origin not allowed"),
# leaving the Web UI blank. Allow the local proxy origin(s) explicitly.
ALLOW_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "ALLOW_ORIGINS", "http://localhost:8080,http://127.0.0.1:8080"
    ).split(",")
    if origin.strip()
]

app = get_fast_api_app(
    agents_dir=AGENT_DIR,
    web=True,
    allow_origins=ALLOW_ORIGINS,
)

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)

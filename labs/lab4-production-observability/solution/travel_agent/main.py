"""Cloud Run HTTP entrypoint serving the hardened ADK Web UI & REST API for travel_agent."""

import logging
import os
import uvicorn
from google.adk.cli.fast_api import get_fast_api_app

logging.basicConfig(level=logging.INFO)

AGENT_DIR = os.path.dirname(os.path.abspath(__file__))

app = get_fast_api_app(
    agents_dir=AGENT_DIR,
    web=True,
    allow_origins=["*"],
)

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)

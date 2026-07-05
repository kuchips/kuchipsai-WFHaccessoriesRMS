# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
import os

import google.auth
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from google.adk.cli.fast_api import get_fast_api_app
from google.cloud import logging as google_cloud_logging

from app.app_utils.telemetry import setup_telemetry
from app.app_utils.typing import Feedback
from app import db

setup_telemetry()
try:
    _, project_id = google.auth.default()
except Exception:
    project_id = "mock-project-id"

logging_client = google_cloud_logging.Client()
logger = logging_client.logger(__name__)
allow_origins = (
    os.getenv("ALLOW_ORIGINS", "").split(",") if os.getenv("ALLOW_ORIGINS") else None
)

# Artifact bucket for ADK
logs_bucket_name = os.environ.get("LOGS_BUCKET_NAME")

AGENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
session_service_uri = None
artifact_service_uri = f"gs://{logs_bucket_name}" if logs_bucket_name else None

app: FastAPI = get_fast_api_app(
    agents_dir=AGENT_DIR,
    web=True,
    artifact_service_uri=artifact_service_uri,
    allow_origins=allow_origins,
    session_service_uri=session_service_uri,
    otel_to_cloud=True,
)
app.title = "kuchips-ai"
app.description = "API for interacting with the Agent kuchips-ai"


@app.post("/feedback")
def collect_feedback(feedback: Feedback) -> dict[str, str]:
    logger.log_struct(feedback.model_dump(), severity="INFO")
    return {"status": "success"}


# Custom API Endpoints for Accessories Request Management System

@app.get("/api/employees")
def get_employees() -> dict:
    """Returns the list of active employees to populate the login simulation dropdown."""
    conn = db.get_db_connection()
    rows = conn.execute("SELECT email, name, department FROM employees WHERE is_active = 1").fetchall()
    conn.close()
    return {"status": "success", "employees": [dict(r) for r in rows]}


@app.get("/api/inventory")
def get_inventory() -> dict:
    """Returns real-time stock levels and accessory catalog details."""
    return {"status": "success", "inventory": db.get_all_inventory()}


@app.get("/api/requests")
def get_requests(email: str) -> dict:
    """Retrieves provisioning requests associated with the authenticated employee email."""
    if not db.employee_exists(email):
        raise HTTPException(status_code=404, detail=f"Employee '{email}' not found or inactive.")
    requests_list = db.get_employee_requests(email)
    employee_info = db.get_employee(email)
    return {
        "status": "success",
        "employee": employee_info,
        "requests": requests_list
    }


# Static Frontend Files Mount

static_dir = os.path.join(AGENT_DIR, "app", "static")
if not os.path.exists(static_dir):
    os.makedirs(static_dir)

# Mount static files (JS, CSS, images) under /static
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/", response_class=HTMLResponse)
def read_index() -> HTMLResponse:
    """Serves the main Accessories Request System Dashboard UI."""
    index_file = os.path.join(static_dir, "index.html")
    if not os.path.exists(index_file):
        raise HTTPException(status_code=404, detail="Frontend index.html file not found.")
    with open(index_file, "r") as f:
        html_content = f.read()
    return HTMLResponse(content=html_content, status_code=200)


# Main execution
if __name__ == "__main__":
    import signal
    import socket
    import uvicorn

    PORT = 8000

    # Enforce database schema instantiation on startup
    db.init_db()

    # Kill any stale process holding the port before binding
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", PORT))
        except OSError:
            import subprocess, sys
            result = subprocess.run(
                ["lsof", "-ti", f":{PORT}"],
                capture_output=True, text=True
            )
            pids = result.stdout.strip().split()
            for pid in pids:
                try:
                    os.kill(int(pid), signal.SIGKILL)
                    print(f"Killed stale process {pid} holding port {PORT}")
                except (ProcessLookupError, ValueError):
                    pass

    uvicorn.run(app, host="0.0.0.0", port=PORT, timeout_graceful_shutdown=0)

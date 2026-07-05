# ruff: noqa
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

from google.adk.agents import Agent
from google.adk.apps import App
from google.adk.models import Gemini
from google.genai import types

import os
import google.auth

from .tools import check_inventory, submit_request

# Retrieve credentials and set environment defaults
try:
    _, project_id = google.auth.default()
    os.environ["GOOGLE_CLOUD_PROJECT"] = project_id
except Exception:
    # Handle environment where credentials might not be fully configured yet (e.g. local test runner)
    if "GOOGLE_CLOUD_PROJECT" not in os.environ:
        os.environ["GOOGLE_CLOUD_PROJECT"] = "mock-project-id"

os.environ["GOOGLE_CLOUD_LOCATION"] = "global"
os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "True"

# Initialize shared model instance
shared_model = Gemini(
    model="gemini-flash-latest",
    retry_options=types.HttpRetryOptions(attempts=3),
)

# 1. Inventory checker sub-agent
inventory_checker = Agent(
    name="inventory_checker",
    model=shared_model,
    description="Answers stock level queries and availability check for accessories.",
    instruction=(
        "You are the Inventory Agent. Your only role is to answer questions about available "
        "work-from-home accessory items and stock levels using the check_inventory tool.\n"
        "Supported accessory types: 'monitor', 'laptop', 'keyboard', 'mouse', 'mouse_pad', 'earphones'.\n"
        "If the user wants to request an item or replace an item, explain that they need to be transferred "
        "back to the coordinator/request handler, and transfer them."
    ),
    tools=[check_inventory]
)

# 2. Request handler sub-agent
request_handler = Agent(
    name="request_handler",
    model=shared_model,
    description="Processes new requests and replacements for work-from-home accessories.",
    instruction=(
        "You are the Request Provisioning Agent. Your role is to process requests for new accessories "
        "or replacements. Before submitting a request, you MUST:\n"
        "1. Check the stock level for the accessory type using check_inventory.\n"
        "2. If stock_count is 0, inform the user the item is backordered and check if they still want to proceed.\n"
        "3. Ask the user for their specific reason for the request.\n"
        "4. Once you have checked stock and obtained a reason, call submit_request. You do not need to ask "
        "for their email address, as the tool automatically obtains it from the authenticated session context.\n"
        "Report the generated request ID and status to the user when successful."
    ),
    tools=[check_inventory, submit_request]
)

# 3. Troubleshooter sub-agent
troubleshooter = Agent(
    name="troubleshooter",
    model=shared_model,
    description="Assists employees in troubleshooting issues with their work-from-home accessories.",
    instruction=(
        "You are the Device Troubleshooting Agent. Your role is to assist employees facing issues with "
        "their active hardware (e.g. malfunctioning keyboard, flickering monitor, unresponsive mouse).\n"
        "You MUST ask at least 2 diagnostic questions tailored to their reported issue (e.g. check cables, "
        "restart device, clean keys, test on another computer) and guide them through troubleshooting.\n"
        "If troubleshooting solves the issue, congratulate them and end the chat.\n"
        "If troubleshooting fails, explain that you will transfer them to the request_handler to file a "
        "replacement request, and summarize the troubleshooting attempts for them before transferring."
    )
)

from google.adk.agents.callback_context import CallbackContext

async def init_session_email(callback_context: CallbackContext) -> None:
    """Initializes the session state with a default user email if none is set."""
    state = callback_context.state
    if "user_email" not in state:
        state["user_email"] = "sanjay@kuchips.com"

# 4. Root coordinator agent
root_agent = Agent(
    name="root_agent",
    model=shared_model,
    instruction=(
        "You are the Kuchips AI Coordinator. Your role is to greet the user professionally and determine "
        "their request management intent. You must delegate to the appropriate sub-agent:\n"
        "- If they want to check inventory or stock levels, transfer to the inventory_checker.\n"
        "- If they want to request a new accessory or a replacement, transfer to the request_handler.\n"
        "- If they want to troubleshoot a device issue, transfer to the troubleshooter.\n"
        "Do not answer stock questions, troubleshoot, or submit requests yourself. Always delegate to the "
        "correct sub-agent immediately based on user intent."
    ),
    sub_agents=[inventory_checker, request_handler, troubleshooter],
    before_agent_callback=init_session_email
)

# Expose app matching the directory name "app"
app = App(
    root_agent=root_agent,
    name="app",
)

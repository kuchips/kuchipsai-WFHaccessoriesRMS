# Implementation Plan - Kuchips AI Accessories Request Management System

This document outlines the end-to-end technical blueprint for the **Kuchips AI - Accessories Request Management System**. This system will orchestrate employee authentication, troubleshoot accessory issues, check real-time stock levels, and provision hardware requests (monitors, laptops, keyboards, mice, etc.) securely using the Gemini-powered Agent Development Kit (ADK).

---

## 1. Architectural Topology

```mermaid
graph TD
    Client[Web UI Dashboard] -->|HTTPS + IAP Auth Header| CloudRun[Google Cloud Run FastAPI App]
    CloudRun -->|ADK Engine| VertexAI[Vertex AI Gemini API]
    CloudRun -->|SQLAlchemy| DB[(Cloud SQL PostgreSQL / SQLite)]
    VertexAI -->|Tool Callbacks| CloudRun
```

### System Architecture Design
The application will be built as a modern, serverless containerized solution:
*   **FastAPI & Python**: Built with a FastAPI backend containerized using the `uv` package manager for ultra-fast, deterministic dependency resolution.
*   **Google Cloud Run**: Container deployed to Cloud Run, providing fully managed, auto-scaling compute (down to 0 instances when idle) with secure HTTPS endpoints and native GCP service account integration.
*   **Vertex AI & Gemini**: Agent logic powered by `gemini-1.5-flash` or `gemini-2.0-flash` endpoints, using Vertex AI with Application Default Credentials (ADC) to drive orchestration and reasoning.
*   **Premium Web UI**: A beautiful, single-page application (SPA) dashboard served directly from FastAPI static folders. In accordance with Google Web Design Guidelines:
    *   **Typography**: Google Fonts Outfit/Inter for clean, state-of-the-art corporate aesthetics.
    *   **Color Palette**: Deep slate backgrounds, indigo accent colors, and glassmorphic card overlays.
    *   **Interactions**: Micro-animations on hover, smooth transitions, and an interactive chat drawer to communicate with the Agent.

### Identity & Access Management (IAM)
*   **Identity Mapping**: The system extracts the user identity directly from Cloud Run Identity-Aware Proxy (IAP) headers: `X-Goog-Authenticated-User-Email` (or custom Authorization JWT tokens in mock local mode).
*   **Authentication Flow**:
    1.  User accesses the Web UI.
    2.  FastAPI middleware extracts the authenticated email (e.g., `sanjay@kuchips.com`).
    3.  The email is injected into the ADK `Session` state (`session.state["user_email"] = email`) at the start of the interaction via a `before_agent_callback`.
    4.  All database transactions, request submissions, and history views are strictly bounded by this `user_email` to prevent privilege escalation or identity spoofing.

---

## 2. Agent Architecture & Playbooks

To keep control flow clean and prevent prompt pollution, the system uses a **Multi-Agent Topology** with LLM Delegation:

```mermaid
graph TD
    Root[Coordinator Root Agent] -->|Delegates| InvAgent[Inventory Agent]
    Root -->|Delegates| ReqAgent[Request Provisioning Agent]
    Root -->|Delegates| TroubleAgent[Troubleshooting Agent]
    TroubleAgent -->|Unresolved Escalation| ReqAgent
```

### Root Agent & Sub-Agent Topology

#### 1. Coordinator (Root Agent)
*   **Purpose**: Initial entry point. Greets the user, determines intent (inventory check, troubleshooting, new accessory request), and routes control to the appropriate sub-agent.
*   **Instruction**: 
    ```
    You are the Kuchips AI Coordinator. Your role is to determine if the user wants to check stock, submit a request/replacement, or troubleshoot an accessory. Delegate to the appropriate specialist agent. Do not attempt to solve requests or troubleshoot yourself.
    ```
*   **Sub-agents**: `inventory_checker`, `request_handler`, `troubleshooter`.

#### 2. Inventory Agent (`inventory_checker`)
*   **Purpose**: Handles queries related to available items, device brands, and current stock count.
*   **Tools**: `check_inventory`.
*   **Instruction**:
    ```
    You are the Inventory Agent. Your only role is to answer questions about available items and stock levels using the check_inventory tool. If the user wants to place a request or replace an item, transfer them back to the coordinator or request handler.
    ```

#### 3. Request Provisioning Agent (`request_handler`)
*   **Purpose**: Securely processes requests for new accessories or replacements.
*   **Tools**: `check_inventory`, `submit_request`.
*   **Instruction**:
    ```
    You are the Request Provisioning Agent. Before calling submit_request, you MUST:
    1. Check inventory for the item_type using check_inventory.
    2. If stock is 0, explain that the item is backordered and ask if they still want to proceed.
    3. Collect the user's specific reason for the request.
    4. Call submit_request with the user_email (from state), item_type, request_type (new/replacement), and reason.
    ```

#### 4. Device Troubleshooting Agent (`troubleshooter`)
*   **Purpose**: Assists users facing issues with active hardware (e.g. flickering monitors, faulty keyboards) before allowing a replacement.
*   **Instruction**:
    ```
    You are the Troubleshooting Agent. When a user reports an issue, ask at least two diagnostic questions (e.g., cables checked, rebooted, tried other ports) based on their device. If troubleshooting resolves the issue, close the session. If troubleshooting fails, transfer the user to the request_handler to file a replacement request, passing along a summary of the troubleshooting steps tried.
    ```

---

## 3. Data Model & State Management

### Database Schema (SQLite/PostgreSQL)

```sql
-- Employees table
CREATE TABLE employees (
    email VARCHAR(255) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    department VARCHAR(255) NOT NULL,
    is_active BOOLEAN DEFAULT TRUE
);

-- Inventory table
CREATE TABLE inventory (
    item_type VARCHAR(100) PRIMARY KEY, -- 'monitor', 'laptop', 'keyboard', 'mouse', 'mouse_pad', 'earphones'
    stock_count INTEGER NOT NULL CHECK (stock_count >= 0),
    unit_cost DECIMAL(10, 2) NOT NULL
);

-- Requests table
CREATE TABLE requests (
    request_id VARCHAR(50) PRIMARY KEY, -- UUID
    employee_email VARCHAR(255) NOT NULL,
    item_type VARCHAR(100) NOT NULL,
    request_type VARCHAR(50) NOT NULL,  -- 'new', 'replacement'
    reason TEXT NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'pending', -- 'pending', 'approved', 'rejected'
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (employee_email) REFERENCES employees(email),
    FOREIGN KEY (item_type) REFERENCES inventory(item_type)
);
```

### Context Retention
*   **Short-Term Conversation History**: Managed locally by `InMemorySessionService` and backed up by a SQLite `session_state` table mapping session events. In production, this transitions to the managed `agent_platform_sessions` API.
*   **Dynamic State Injection**: The `before_agent_callback` ensures that the authenticated `user_email` is always injected into the agent's context under `session.state["user_email"]`. The system prompt references `{user_email}` dynamically to personalize and restrict model reasoning.

---

## 4. Tool & API Integration

The agents interact with the mock system through two Python function tools exposed to the ADK `Runner`:

### 1. `check_inventory`
```python
def check_inventory(item_type: str) -> dict:
    """Checks the real-time stock level for a specific type of work-from-home accessory.

    Args:
        item_type: The category of accessory. Must be one of:
                   'monitor', 'laptop', 'keyboard', 'mouse', 'mouse_pad', 'earphones'.

    Returns:
        dict containing 'status', 'item_type', and 'stock_count'.
    """
    # Database query execution...
    return {"status": "success", "item_type": item_type, "stock_count": stock_count}
```

### 2. `submit_request`
```python
from google.adk.tools import ToolContext

def submit_request(
    item_type: str,
    request_type: str,
    reason: str,
    tool_context: ToolContext
) -> dict:
    """Submits an accessories request or replacement on behalf of the employee.

    Args:
        item_type: The accessory requested ('monitor', 'laptop', 'keyboard', 'mouse', 'mouse_pad', 'earphones').
        request_type: Type of request. Must be 'new' or 'replacement'.
        reason: The employee's reason for the request.

    Returns:
        dict containing the submission result, including 'request_id' and 'status'.
    """
    employee_email = tool_context.state.get("user_email")
    if not employee_email:
        return {"status": "error", "message": "Unauthorized: No employee email found in session context."}

    # Perform DB insertion and decrement stock
    return {
        "status": "success",
        "request_id": str(uuid.uuid4()),
        "employee_email": employee_email,
        "item_type": item_type,
        "request_type": request_type,
        "status": "pending"
    }
```

---

## 5. Step-by-Step Agentic Workflow

### Milestone 1: Setup & Initialization
1.  Initialize the project:
    ```bash
    agents-cli scaffold create kuchips-ai --agent adk --prototype
    ```
2.  Install dependencies including `fastapi`, `sqlalchemy`, and database drivers:
    ```bash
    uv add fastapi uvicorn sqlalchemy sqlite3
    ```

### Milestone 2: Mock Database & Database Seeds
1.  Create `app/db.py` defining the SQLite database models, initialization helper, and default seed data (mock employees and inventory stock).

### Milestone 3: Tool & Agent Implementation
1.  Create `app/tools.py` containing the two tools (`check_inventory`, `submit_request`) integrated with `app/db.py`.
2.  Modify `app/agent.py` to define the multi-agent topology: `coordinator`, `inventory_checker`, `request_handler`, and `troubleshooter` with clear system instructions and delegation parameters.

### Milestone 4: FastAPI Web Server & UI integration
1.  Create `app/fast_api_app.py` serving a clean web interface (`index.html`, `style.css`, `script.js` in a `static/` directory).
2.  Set up API routes `/chat` (passing messages to the ADK `Runner` and extracting session context) and `/requests` (returning history for the logged-in email).

### Milestone 5: Local Validation & Eval Running
1.  Generate and run evaluation cases:
    ```bash
    agents-cli eval run
    ```
2.  Ensure that agent behavior is robust against edge cases (e.g. inventory depleted, invalid emails).

### Milestone 6: Deployment Enhancement & Cloud Deployment
1.  Enhance with Cloud Run targets:
    ```bash
    agents-cli scaffold enhance . --deployment-target cloud_run
    ```
2.  Deploy:
    ```bash
    agents-cli deploy
    ```

---

## Open Questions

> [!IMPORTANT]
> 1. **Authentication Header**: Should we support IAP headers (`X-Goog-Authenticated-User-Email`) directly in this prototype, or build a simple mock dropdown UI on the client allowing users to toggle between different employee emails to test security bounds?
> 2. **Inventory Depletion**: Should the system automatically deny request submission if `stock_count` is 0, or is submission allowed with a status of "backordered" (leaving approval to a human administrator)?

## Verification Plan

### Automated Tests
- Running `agents-cli eval run` to grade response accuracy and tool calling contracts.
- Python unit tests (`pytest`) covering the FastAPI routes and database query layers.

### Manual Verification
- Testing user switching in the UI to confirm user email restriction is enforced (i.e. User A cannot view User B's requested accessories).

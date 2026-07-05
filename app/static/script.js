// Frontend Javascript logic for Kuchips AI Dashboard

document.addEventListener("DOMContentLoaded", () => {
    // State variables
    let activeEmail = "";
    let sessionId = generateSessionId();

    // DOM Elements
    const employeeSelect = document.getElementById("employee-select");
    const userNameDisplay = document.getElementById("user-name-display");
    const userDeptDisplay = document.getElementById("user-dept-display");
    const inventoryListContainer = document.getElementById("inventory-list-container");
    const requestsTableBody = document.getElementById("requests-table-body");
    const refreshRequestsBtn = document.getElementById("refresh-requests-btn");
    const chatMessagesContainer = document.getElementById("chat-messages-container");
    const chatInput = document.getElementById("chat-input");
    const chatSendBtn = document.getElementById("chat-send-btn");
    const clearChatBtn = document.getElementById("clear-chat-btn");
    const typingIndicator = document.getElementById("typing-indicator");
    const subAgentBadgeContainer = document.getElementById("sub-agent-badge");

    // Initialize application
    init();

    async function init() {
        await loadEmployees();
        await loadInventory();
        setupEventListeners();
    }

    // Generate a unique session ID
    function generateSessionId() {
        return "sess_" + Math.random().toString(36).substring(2, 15);
    }

    // 1. Fetch and load employees
    async function loadEmployees() {
        try {
            const response = await fetch("/api/employees");
            const data = await response.json();
            if (data.status === "success") {
                employeeSelect.innerHTML = "";
                data.employees.forEach(emp => {
                    const option = document.createElement("option");
                    option.value = emp.email;
                    option.textContent = `${emp.name} (${emp.email})`;
                    option.dataset.name = emp.name;
                    option.dataset.dept = emp.department;
                    employeeSelect.appendChild(option);
                });
                
                // Select first employee as default
                if (data.employees.length > 0) {
                    selectEmployee(data.employees[0].email, data.employees[0].name, data.employees[0].department);
                }
            }
        } catch (error) {
            console.error("Error loading employees:", error);
        }
    }

    // Set employee context and create a fresh ADK session
    function selectEmployee(email, name, dept) {
        activeEmail = email;
        userNameDisplay.textContent = name;
        userDeptDisplay.textContent = dept;
        sessionId = generateSessionId(); // Fresh session per identity switch
        createSession().then(() => loadRequests(email));
    }

    // Create a new ADK session with user_email injected into initial state
    async function createSession() {
        try {
            const response = await fetch(
                `/apps/app/users/${encodeURIComponent(activeEmail)}/sessions`,
                {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        session_id: sessionId,
                        state: { user_email: activeEmail }
                    })
                }
            );
            if (!response.ok) {
                const err = await response.json().catch(() => ({}));
                // "already exists" is fine on retries
                if (err.detail && !String(err.detail).includes("already exists")) {
                    console.warn("Session creation warning:", err);
                }
            }
        } catch (e) {
            console.warn("Session pre-creation failed:", e);
        }
    }

    // 2. Fetch and load request history
    async function loadRequests(email) {
        if (!email) return;
        try {
            const response = await fetch(`/api/requests?email=${encodeURIComponent(email)}`);
            const data = await response.json();
            if (data.status === "success") {
                renderRequests(data.requests);
            }
        } catch (error) {
            console.error("Error loading requests:", error);
        }
    }

    // Render requests in the table
    function renderRequests(requests) {
        requestsTableBody.innerHTML = "";
        if (requests.length === 0) {
            requestsTableBody.innerHTML = `
                <tr>
                    <td colspan="6" class="empty-state">
                        <i class="fa-solid fa-inbox"></i>
                        <p>No accessories requests found for this employee.</p>
                    </td>
                </tr>
            `;
            return;
        }

        requests.forEach(req => {
            const tr = document.createElement("tr");
            
            // Format status badge
            let badgeClass = "badge pending";
            if (req.status === "approved") badgeClass = "badge approved";
            if (req.status === "backordered") badgeClass = "badge backordered";
            if (req.status === "rejected") badgeClass = "badge rejected";

            // Format date
            const dateStr = new Date(req.created_at).toLocaleDateString(undefined, {
                year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'
            });

            tr.innerHTML = `
                <td><strong>${req.request_id}</strong></td>
                <td style="text-transform: capitalize;">${req.item_type}</td>
                <td style="text-transform: uppercase; font-size: 0.75rem;">${req.request_type}</td>
                <td><span class="${badgeClass}">${req.status}</span></td>
                <td>${escapeHtml(req.reason)}</td>
                <td>${dateStr}</td>
            `;
            requestsTableBody.appendChild(tr);
        });
    }

    // 3. Fetch and load inventory stock
    async function loadInventory() {
        try {
            const response = await fetch("/api/inventory");
            const data = await response.json();
            if (data.status === "success") {
                renderInventory(data.inventory);
            }
        } catch (error) {
            console.error("Error loading inventory:", error);
        }
    }

    // Render inventory stock indicators
    function renderInventory(inventory) {
        inventoryListContainer.innerHTML = "";
        inventory.forEach(item => {
            const itemDiv = document.createElement("div");
            itemDiv.className = "inventory-item";

            // Determine stock level class and width
            let badgeClass = "inv-badge instock";
            let badgeText = `${item.stock_count} Available`;
            let barColor = "var(--success)";
            const maxVal = 15; // Normalize bar width
            const percent = Math.min((item.stock_count / maxVal) * 100, 100);

            if (item.stock_count === 0) {
                badgeClass = "inv-badge outstock";
                badgeText = "Out of Stock";
                barColor = "var(--danger)";
            } else if (item.stock_count <= 2) {
                badgeClass = "inv-badge limited";
                badgeText = "Limited Stock";
                barColor = "var(--warning)";
            }

            itemDiv.innerHTML = `
                <div class="inv-row">
                    <span class="inv-name">${item.item_type.replace('_', ' ')}</span>
                    <span class="${badgeClass}">${badgeText}</span>
                </div>
                <div class="inv-progress-bar">
                    <div class="inv-progress" style="width: ${percent}%; background-color: ${barColor};"></div>
                </div>
            `;
            inventoryListContainer.appendChild(itemDiv);
        });
    }

    // Setup Event Listeners
    function setupEventListeners() {
        // Dropdown selection change
        employeeSelect.addEventListener("change", (e) => {
            const selectedOpt = e.target.options[e.target.selectedIndex];
            selectEmployee(
                selectedOpt.value, 
                selectedOpt.dataset.name, 
                selectedOpt.dataset.dept
            );
        });

        // Refresh request logs manually
        refreshRequestsBtn.addEventListener("click", () => {
            loadRequests(activeEmail);
            loadInventory();
        });

        // Chat send button click
        chatSendBtn.addEventListener("click", sendMessage);

        // Chat keypress send (Enter)
        chatInput.addEventListener("keydown", (e) => {
            if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                sendMessage();
            }
        });

        // Clear chat and reset session
        clearChatBtn.addEventListener("click", () => {
            sessionId = generateSessionId();
            createSession();
            chatMessagesContainer.innerHTML = `
                <div class="message bot-message">
                    Session reset. How can I assist you with your accessories today?
                </div>
            `;
            updateAgentBadge("root_agent");
        });
    }

    // Chat Message Processing
    async function sendMessage() {
        const text = chatInput.value.trim();
        if (!text) return;

        // Clear input and display user bubble
        chatInput.value = "";
        appendMessage(text, "user-message");
        scrollChat();

        // Show typing indicator
        typingIndicator.style.display = "flex";
        scrollChat();

        try {
            // Build the payload mapping user identity securely to session metadata via state_delta
            const payload = {
                app_name: "app",
                user_id: activeEmail,
                session_id: sessionId,
                new_message: {
                    role: "user",
                    parts: [{ text: text }]
                }
            };

            const response = await fetch("/run", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify(payload)
            });

            if (!response.ok) {
                throw new Error("HTTP error " + response.status);
            }

            const events = await response.json();
            
            // Hide typing indicator
            typingIndicator.style.display = "none";

            // Process response events
            if (events && events.length > 0) {
                let lastAuthor = "root_agent";
                
                events.forEach(evt => {
                    if (evt.author && evt.author !== "user") {
                        lastAuthor = evt.author;
                    }
                    
                    if (evt.content && evt.content.parts) {
                        evt.content.parts.forEach(part => {
                            if (part.text) {
                                appendMessage(part.text, "bot-message");
                            }
                        });
                    }
                });
                
                updateAgentBadge(lastAuthor);
            } else {
                appendMessage("I received your message but didn't have a structured response. Let me know how I can help.", "bot-message");
            }
            
            // Refresh inventory and request tables to show state updates in real-time
            await loadRequests(activeEmail);
            await loadInventory();
            scrollChat();

        } catch (error) {
            typingIndicator.style.display = "none";
            appendMessage("Sorry, I encountered an error communicating with the agent server. Please make sure the backend is active.", "bot-message");
            console.error("Agent error:", error);
            scrollChat();
        }
    }

    // Append chat bubbles
    function appendMessage(text, className) {
        const msgDiv = document.createElement("div");
        msgDiv.className = `message ${className}`;
        msgDiv.textContent = text;
        chatMessagesContainer.appendChild(msgDiv);
    }

    // Scroll chat to bottom
    function scrollChat() {
        chatMessagesContainer.scrollTop = chatMessagesContainer.scrollHeight;
    }

    // Update the sub-agent indicator badge
    function updateAgentBadge(author) {
        subAgentBadgeContainer.innerHTML = "";
        
        let label = "Coordinator";
        let badgeClass = "badge-coordinator";

        if (author === "inventory_checker") {
            label = "Inventory Agent";
            badgeClass = "badge-subagent";
        } else if (author === "request_handler") {
            label = "Request Provisioner";
            badgeClass = "badge-subagent";
        } else if (author === "troubleshooter") {
            label = "Troubleshooter";
            badgeClass = "badge-subagent";
        }

        const span = document.createElement("span");
        span.className = `badge ${badgeClass}`;
        span.textContent = label;
        subAgentBadgeContainer.appendChild(span);
    }

    // Basic HTML escaping
    function escapeHtml(text) {
        return text
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }
});

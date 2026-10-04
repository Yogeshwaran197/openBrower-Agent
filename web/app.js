const taskInput = document.getElementById("task-input");
const runBtn = document.getElementById("run-btn");
const statusBar = document.getElementById("status-bar");
const statusText = document.getElementById("status-text");
const statusSpinner = document.getElementById("status-spinner");
const currentStepEl = document.getElementById("current-step");
const maxStepsEl = document.getElementById("max-steps");
const reasoningLog = document.getElementById("reasoning-log");
const outputData = document.getElementById("output-data");
const actionHistory = document.getElementById("action-history");
const actionHistorySection = document.getElementById("action-history-section");
const clearLogBtn = document.getElementById("clear-log");
const copyDataBtn = document.getElementById("copy-data");
const liveView = document.getElementById("live-view");
const liveUrl = document.getElementById("live-url");
const livePlaceholder = document.getElementById("live-placeholder");

let ws = null;
let isRunning = false;

function connect(task) {
    const protocol = location.protocol === "https:" ? "wss:" : "ws:";
    ws = new WebSocket(`${protocol}//${location.host}/ws?task=${encodeURIComponent(task)}`);

    ws.onopen = () => {
        isRunning = true;
        runBtn.disabled = true;
        statusBar.style.display = "flex";
        statusSpinner.className = "spinner";
        setStatus("Initializing agent...");
        clearLog();
    };

    ws.onmessage = (event) => {
        const msg = JSON.parse(event.data);
        handleEvent(msg);
    };

    ws.onclose = () => {
        isRunning = false;
        runBtn.disabled = false;
    };

    ws.onerror = () => {
        setStatus("Connection error. Is the server running?");
        statusSpinner.className = "spinner failed";
        isRunning = false;
        runBtn.disabled = false;
    };
}

function handleEvent(msg) {
    switch (msg.type) {
        case "frame":
            // Live browser frame streamed from the server as base64 JPEG.
            liveView.src = "data:image/jpeg;base64," + msg.image;
            liveView.style.display = "block";
            livePlaceholder.style.display = "none";
            liveUrl.textContent = msg.title ? `${msg.title} — ${msg.url}` : msg.url;
            break;

        case "status":
            setStatus(msg.message);
            if (msg.step !== undefined) {
                currentStepEl.textContent = msg.step;
            }
            if (msg.max_steps !== undefined) {
                maxStepsEl.textContent = msg.max_steps;
            }
            break;

        case "observe":
            addLog("observe", "Observe", `Page: ${msg.title} (${msg.url})`, `Elements: ${msg.element_count}`);
            break;

        case "reason":
            addLog("reason", "Reason", msg.reasoning, `Plan: ${msg.action_type}${msg.target ? " -> " + msg.target : ""}`);
            break;

        case "act":
            addLog("act", "Action", `${msg.action_type}: ${msg.reasoning}`, msg.target ? `Target: ${msg.target}` : "");
            break;

        case "verify":
            const verifyClass = msg.success ? "verify-success" : "verify-fail";
            const verifyLabel = msg.success ? "Verify OK" : "Verify FAILED";
            addLog(verifyClass, verifyLabel, msg.message || "Check complete");
            break;

        case "action_record":
            addActionCard(msg);
            break;

        case "error":
            addLog("error", "Error", msg.message);
            break;

        case "done":
            setStatus(msg.message || "Task complete!");
            statusSpinner.className = "spinner done";
            isRunning = false;
            runBtn.disabled = false;
            if (msg.extracted_data && Object.keys(msg.extracted_data).length > 0) {
                showExtractedData(msg.extracted_data);
            }
            break;
    }
}

function setStatus(text) {
    statusText.textContent = text;
}

function clearLog() {
    reasoningLog.innerHTML = "";
    outputData.innerHTML = `
        <div class="empty-state">
            <svg width="48" height="48" viewBox="0 0 48 48" fill="none" stroke="#64748b" stroke-width="1.5">
                <rect x="8" y="8" width="32" height="32" rx="4"/>
                <path d="M16 20H32M16 26H28M16 32H24"/>
            </svg>
            <p>Extracted data will appear here when the task completes</p>
        </div>`;
    actionHistory.innerHTML = "";
    actionHistorySection.style.display = "none";
    copyDataBtn.style.display = "none";
    liveView.removeAttribute("src");
    liveView.style.display = "none";
    livePlaceholder.style.display = "flex";
    liveUrl.textContent = "Waiting for browser…";
}

function addLog(type, label, text, detail) {
    const entry = document.createElement("div");
    entry.className = `log-entry ${type}`;
    entry.innerHTML = `
        <span class="log-label">${label}</span>
        <div class="log-text">${escapeHtml(text)}</div>
        ${detail ? `<div class="log-target">${escapeHtml(detail)}</div>` : ""}
    `;
    reasoningLog.appendChild(entry);
    reasoningLog.scrollTop = reasoningLog.scrollHeight;
}

function addActionCard(msg) {
    actionHistorySection.style.display = "block";
    const card = document.createElement("div");
    card.className = "action-card";
    const stepClass = msg.success ? "" : "failed";
    const verifyClass = msg.success ? "success" : "failed";
    const verifyText = msg.success ? "Success" : `Failed: ${msg.error || "unknown"}`;
    card.innerHTML = `
        <div class="step-num ${stepClass}">${msg.step}</div>
        <div class="step-details">
            <div class="step-action">${escapeHtml(msg.action_type)}: ${escapeHtml(msg.target || "")}</div>
            <div class="step-reasoning">${escapeHtml(msg.reasoning)}</div>
            <div class="step-verify ${verifyClass}">${escapeHtml(verifyText)}</div>
        </div>
    `;
    actionHistory.appendChild(card);
    actionHistory.scrollTop = actionHistory.scrollHeight;
}

function showExtractedData(data) {
    const json = JSON.stringify(data, null, 2);
    outputData.innerHTML = `<div class="data-json">${syntaxHighlight(json)}</div>`;
    copyDataBtn.style.display = "inline-flex";
}

function syntaxHighlight(json) {
    json = escapeHtml(json);
    return json.replace(
        /("(\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+\-]?\d+)?)/g,
        (match) => {
            let cls = "number";
            if (/^"/.test(match)) {
                if (/:$/.test(match)) {
                    cls = "key";
                } else {
                    cls = "string";
                }
            } else if (/true|false/.test(match)) {
                cls = "number";
            } else if (/null/.test(match)) {
                cls = "null";
            }
            return `<span class="${cls}">${match}</span>`;
        }
    );
}

function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = str;
    return div.innerHTML;
}

// ---- Event listeners ----
runBtn.addEventListener("click", () => {
    const task = taskInput.value.trim();
    if (!task || isRunning) return;
    connect(task);
});

taskInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
        runBtn.click();
    }
});

clearLogBtn.addEventListener("click", () => {
    clearLog();
});

copyDataBtn.addEventListener("click", () => {
    const text = outputData.textContent;
    navigator.clipboard.writeText(text).then(() => {
        copyDataBtn.textContent = "Copied!";
        setTimeout(() => {
            copyDataBtn.innerHTML = `<svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="4" y="4" width="8" height="8" rx="1"/><path d="M10 4V3C10 2.45 9.55 2 9 2H3C2.45 2 2 2.45 2 3V9C2 9.55 2.45 10 3 10H4"/></svg>`;
        }, 1500);
    });
});

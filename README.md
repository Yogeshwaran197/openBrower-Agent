# OpenBrower Agent

An AI-powered browser automation agent that observes, reasons about, and interacts with web pages autonomously using an LLM.

## Overview

OpenBrower Agent is a Python application that takes a plain-English task description (e.g. *"Find the cheapest laptop on Amazon under $500"*) and executes it in a **visible browser** (headless is optional). The agent uses a **LangGraph state machine** to cycle through observe → reason → act loops until the task is complete or a step limit is reached. The web UI streams a live view of the browser as the agent works.

The agent sees the page through **accessibility tree snapshots** (not screenshots), reasons about what to do next via an LLM, and executes browser actions like clicking, typing, scrolling, navigating, and extracting data.

## How It Works

The agent runs a loop with five stages:

```
initialize → observe → reason → act → [respond or loop]
```

1. **Initialize** — The LLM decomposes the user's task into ordered sub-steps. A Chromium browser is launched via Playwright (visible by default).
2. **Observe** — The current page state is captured using Playwright's `aria_snapshot()`, which produces an accessibility tree (ARIA roles, labels, text content).
3. **Reason** — The page snapshot, task description, sub-steps, action history, and any verification errors are sent to the LLM. The LLM chooses the single next action (e.g. click a button, type into a search box, navigate to a URL).
4. **Act** — The chosen action is executed on the page. After execution, a verification step checks whether the action had the expected effect (URL changed, DOM updated, no errors appeared).
5. **Respond** — If the LLM chooses `DONE` or `FAIL`, or the step limit (default: 10) is reached, the agent returns a final result with any extracted data.

### Routing Logic

After each action, the agent decides what to do next:

- If the action failed and retries remain → re-reason (try a different approach)
- If the action succeeded → observe the new page state and continue
- If the task is done, failed, or max steps reached → respond with the final result

## Project Structure

```
OpenBrower Agent/
├── main.py                    # Entry point (print hello)
├── src/
│   ├── main.py                # CLI entry: parses args, runs the agent
│   ├── config.py              # Settings from .env / environment variables
│   ├── agent/
│   │   ├── state.py           # TypedDict defining the agent's state
│   │   ├── graph.py           # LangGraph state machine definition
│   │   └── nodes.py           # Node functions (initialize, observe, reason, act, respond)
│   ├── browser/
│   │   ├── engine.py          # Playwright browser lifecycle management
│   │   ├── observer.py        # Captures page state via aria_snapshot()
│   │   └── executor.py        # Executes actions and verifies results
│   ├── llm/
│   │   ├── client.py          # Groq LLM wrapper with structured output
│   │   └── prompts.py         # System and user prompts for each reasoning step
│   └── models/
│       ├── action.py          # Action, ActionType, ActionRecord models
│       ├── observation.py     # Observation, VerifyResult models
│       ├── result.py          # AgentResponse, StepLog, ExtractionResult
│       └── task.py            # TaskDecomposition model
├── web/
│   └── app.js                 # Web UI
├── tests/
│   ├── test_observer.py
│   ├── test_executor.py
│   └── test_models.py
├── pyproject.toml             # Project config and dependencies
├── .env                       # API keys (not committed)
└── uv.lock                    # Dependency lock file
```

## Supported Actions

The agent can perform these browser actions:

| Action | Description |
|--------|-------------|
| `NAVIGATE` | Go to a URL |
| `CLICK` | Click an element (by CSS selector, accessible name, label, or text) |
| `TYPE` | Type text into an input field |
| `SELECT` | Select an option from a dropdown |
| `SCROLL` | Scroll the page up or down |
| `EXTRACT` | Extract structured data from the page using the LLM |
| `WAIT` | Wait for an element to become visible |
| `DONE` | Task completed successfully |
| `FAIL` | Task cannot be completed |

## Tech Stack

- **Python 3.13+** — Language runtime
- **LangGraph / LangChain** — Agent loop and structured LLM output
- **Groq API** — Fast LLM inference (default model: `qwen/qwen3.8-27b`)
- **Playwright** — Chromium browser automation (visible by default)
- **Pydantic** — Data models and settings validation
- **FastAPI + WebSockets** — Web server interface
- **uv** — Package management

## Setup

### Prerequisites

- Python 3.13 or higher
- A [Groq API key](https://console.groq.com/keys)

### Installation

```bash
# Clone the repository
git clone <repo-url>
cd "OpenBrower Agent"

# Install dependencies
uv sync

# Install Playwright browsers
uv run playwright install chromium
```

### Configuration

Create a `.env` file in the project root:

```
GROQ_API_KEY=gsk_your_key_here
```

Optional settings (can also be set as environment variables with `OB_` prefix):

| Variable | Default | Description |
|----------|---------|-------------|
| `GROQ_MODEL` | `qwen/qwen3.8-27b` | LLM model to use |
| `GROQ_MAX_TOKENS` | `4096` | Max tokens per LLM response |
| `OB_BROWSER_HEADLESS` | `false` | Run browser in headless/background mode (default is visible) |
| `OB_BROWSER_SLOW_MO` | `300` | Delay between Playwright actions (ms) |
| `OB_BROWSER_TIMEOUT` | `30000` | Page timeout (ms) |
| `OB_BROWSER_LIVE_VIEW` | `true` | Stream the browser into the web UI over the WebSocket |
| `OB_BROWSER_SCREENCAST_FPS` | `4` | Live-view frame rate (frames per second) |
| `OB_BROWSER_SCREENCAST_QUALITY` | `60` | Live-view JPEG quality (1-100) |
| `OB_MAX_STEPS` | `10` | Max agent loop iterations |

## Usage

### CLI

```bash
# Run a task
uv run python -m src.main "Find the price of iPhone 15 on Amazon"

# Another example
uv run python -m src.main "Search for Python tutorials on YouTube and list the first 3 results"
```

The agent prints each step as it runs:

```
============================================================
TASK: Find the price of iPhone 15 on Amazon
============================================================

[Step 1]
  Reasoning: I need to navigate to Amazon first.
  Action: navigate
  Target: None
  Value: https://www.amazon.com
  Verify: Success: OK

[Step 2]
  Reasoning: Now I'll search for iPhone 15 in the search box.
  Action: type
  Target: search box
  Value: iPhone 15
  Verify: Success: OK

...

============================================================
STATUS: COMPLETED
STEPS: 4
RESULT: Task completed.
DATA: {
  "product_name": "Apple iPhone 15",
  "price": "$799.00"
}
============================================================
```

### Running Tests

```bash
uv run pytest
```

### Linting

```bash
uv run ruff check .
```

## Architecture Details

### State Management

The agent maintains a typed state (`AgentState`) that flows through every node in the graph. Key fields:

- `task` — The original user request
- `task_steps` — Decomposed sub-steps from the LLM
- `observation` — Current page state (accessibility tree snapshot)
- `chosen_action` — The action the LLM decided to take
- `action_history` — Log of all past actions with success/failure status
- `extracted_data` — Data pulled from pages via EXTRACT actions
- `attempt_count` — Number of steps taken so far

### Page Observation

Instead of screenshots, the agent uses **accessibility tree snapshots** (`aria_snapshot()`). This produces a structured YAML-like representation of the page's ARIA roles, labels, and text content — much more token-efficient than raw HTML or images, and sufficient for the LLM to understand page structure and find interactive elements.

### Action Verification

After executing an action, the agent verifies the result by checking:

- Whether the URL changed (for navigation)
- Whether the DOM changed (for clicks, typing)
- Whether error messages appeared on the page
- Whether modals/dialogs opened
- Whether input values match what was typed

If verification fails, the error is passed back to the LLM so it can reason about what went wrong and try a different approach.

### Data Extraction

When the agent needs to pull structured data from a page, it uses an `EXTRACT` action. The page snapshot is sent to the LLM with a prompt asking it to extract specific fields as JSON. This allows the agent to collect information like product prices, search results, or form data.

## License

See LICENSE file for details.

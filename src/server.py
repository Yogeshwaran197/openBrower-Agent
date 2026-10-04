from __future__ import annotations

import contextlib
import time
from pathlib import Path

from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from src.agent.graph import build_graph
from src.agent.state import AgentState
from src.browser.engine import BrowserEngine
from src.config import load_settings
from src.llm.client import LLMClient

app = FastAPI(title="OpenBrowser Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

web_dir = Path(__file__).parent.parent / "web"
app.mount("/static", StaticFiles(directory=str(web_dir)), name="static")


@app.get("/", response_class=HTMLResponse)
async def index():
    return FileResponse(str(web_dir / "index.html"))


async def send_event(ws: WebSocket, event: dict):
    """Send a JSON event to the WebSocket client."""
    with contextlib.suppress(Exception):
        await ws.send_json(event)


async def run_agent_ws(task: str, ws: WebSocket):
    """Run the agent and stream events to the WebSocket client."""
    settings = load_settings()

    if not settings.groq_api_key:
        await send_event(ws, {"type": "error", "message": "GROQ_API_KEY not set"})
        return

    llm = LLMClient(settings)
    engine = BrowserEngine(settings)
    graph = build_graph(llm, engine)

    # Throttle live-view frames to browser_screencast_fps so the WebSocket is
    # not flooded and the agent is not slowed down.
    frame_interval = 1.0 / max(settings.browser_screencast_fps, 1)
    last_frame_at = 0.0

    async def send_frame(image: str, metadata: dict) -> None:
        nonlocal last_frame_at
        now = time.monotonic()
        if now - last_frame_at < frame_interval:
            return  # drop this frame; we are already at the target rate
        last_frame_at = now

        page = engine.active_page
        url = ""
        title = ""
        if page is not None:
            url = page.url
            with contextlib.suppress(Exception):
                title = await page.title()
        await send_event(ws, {
            "type": "frame",
            "image": image,
            "url": url,
            "title": title,
        })

    initial_state: AgentState = {
        "task": task,
        "task_steps": [],
        "page_url": "",
        "page_title": "",
        "observation": None,
        "reasoning": "",
        "current_plan": "",
        "chosen_action": None,
        "action_history": [],
        "step_logs": [],
        "extracted_data": {},
        "final_response": None,
        "attempt_count": 0,
        "max_steps": settings.max_steps,
        "verify_error": None,
        "status": "pending",
        "previous_url": "",
    }

    try:
        await send_event(ws, {"type": "status", "message": "Decomposing task..."})

        async for event in graph.astream(initial_state):
            for node_name, node_output in event.items():
                if not node_output or not isinstance(node_output, dict):
                    continue

                if node_name == "initialize":
                    steps = node_output.get("task_steps", [])
                    # The initialize node has started the browser by now.
                    await engine.start_screencast(send_frame)
                    await send_event(ws, {
                        "type": "status",
                        "message": f"Task decomposed into {len(steps)} steps. Opening browser...",
                        "step": 0,
                        "max_steps": settings.max_steps,
                    })

                elif node_name == "observe":
                    obs = node_output.get("observation")
                    if obs:
                        await send_event(ws, {
                            "type": "observe",
                            "url": obs.url,
                            "title": obs.title,
                            "element_count": obs.element_count,
                        })

                elif node_name == "reason":
                    action = node_output.get("chosen_action")
                    if action:
                        await send_event(ws, {
                            "type": "reason",
                            "reasoning": action.reasoning,
                            "action_type": action.type.value,
                            "target": action.target or "",
                            "value": action.value or "",
                        })

                elif node_name == "act":
                    step = node_output.get("attempt_count", 0)
                    logs = node_output.get("step_logs", [])
                    action_history = node_output.get("action_history", [])

                    await send_event(ws, {
                        "type": "status",
                        "message": f"Executing step {step}...",
                        "step": step,
                    })

                    if logs:
                        last = logs[-1]
                        verify_ok = "Success" in last.verify_result
                        await send_event(ws, {
                            "type": "verify",
                            "success": verify_ok,
                            "message": last.verify_result,
                        })

                    if action_history:
                        last_record = action_history[-1]
                        await send_event(ws, {
                            "type": "action_record",
                            "step": step,
                            "action_type": last_record.action.type.value,
                            "target": last_record.action.target or "",
                            "reasoning": last_record.action.reasoning,
                            "success": last_record.success,
                            "error": last_record.error,
                        })

                elif node_name == "respond":
                    status = node_output.get("status", "completed")
                    final = node_output.get("final_response", "Done")
                    await send_event(ws, {
                        "type": "done",
                        "message": f"{'Completed' if status == 'completed' else 'Failed'}: {final}",
                        "status": status,
                        "extracted_data": node_output.get("extracted_data", {}),
                    })

    except Exception as e:
        await send_event(ws, {"type": "error", "message": str(e)})
    finally:
        with contextlib.suppress(Exception):
            await engine.stop_screencast()
        await engine.close()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, task: str = ""):
    await websocket.accept()
    if not task:
        await send_event(websocket, {"type": "error", "message": "No task provided"})
        await websocket.close()
        return

    await run_agent_ws(task, websocket)
    with contextlib.suppress(Exception):
        await websocket.close()


def main():
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()

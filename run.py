"""
Entry point for running the app on Windows.

IMPORTANT — do NOT use `uvicorn app.main:app --reload` directly on Windows.

When Uvicorn's reload mode is active, Config.use_subprocess returns True, and
uvicorn/loops/asyncio.py explicitly creates a SelectorEventLoop (not Proactor).
Playwright needs asyncio.create_subprocess_exec, which raises NotImplementedError
on SelectorEventLoop. The two are mutually incompatible on Windows.

Production / demo:   python run.py              (no reload, ProactorEventLoop)
Development:         python run_dev.py          (reload enabled, Playwright disabled)
"""
from __future__ import annotations

import sys

if sys.platform == "win32":
    import asyncio
    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
    )

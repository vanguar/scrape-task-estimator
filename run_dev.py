"""
Development entry point — file watching / hot reload enabled.

WARNING: Playwright (browser runtime) does NOT work in this mode on Windows.
Uvicorn's reload mechanism sets use_subprocess=True which forces SelectorEventLoop,
and SelectorEventLoop raises NotImplementedError at asyncio.create_subprocess_exec
(the call Playwright uses to launch Chromium).

For full Playwright support use:  python run.py  (no reload)
"""
from __future__ import annotations

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )

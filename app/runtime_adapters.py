from __future__ import annotations

from app.execution_contract import ExecutionRequest, ExecutionResult, RuntimeAdapter
from app.runner.api_runner import ApiRunner
from app.runner.browser_runner import BrowserRunner
from app.runner.embedded_json_runner import EmbeddedJsonRunner
from app.runner.universal_html_runner import UniversalHtmlRunner


class HttpHtmlRuntimeAdapter(RuntimeAdapter):
    adapter_name = "http_html"

    def __init__(self) -> None:
        self._runner = UniversalHtmlRunner()

    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        result = await self._runner.run(request.build_result)
        return ExecutionResult(
            adapter_name=self.adapter_name,
            runner_result=result,
        )


class ApiRuntimeAdapter(RuntimeAdapter):
    adapter_name = "api"

    def __init__(self) -> None:
        self._runner = ApiRunner()

    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        result = await self._runner.run(request.build_result)
        return ExecutionResult(
            adapter_name=self.adapter_name,
            runner_result=result,
        )


class EmbeddedJsonRuntimeAdapter(RuntimeAdapter):
    adapter_name = "embedded_json"

    def __init__(self) -> None:
        self._runner = EmbeddedJsonRunner()

    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        result = await self._runner.run(request.build_result)
        return ExecutionResult(
            adapter_name=self.adapter_name,
            runner_result=result,
        )


class BrowserRuntimeAdapter(RuntimeAdapter):
    adapter_name = "browser"

    def __init__(self) -> None:
        self._runner = BrowserRunner()

    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        result = await self._runner.run(request.build_result)
        return ExecutionResult(
            adapter_name=self.adapter_name,
            runner_result=result,
        )
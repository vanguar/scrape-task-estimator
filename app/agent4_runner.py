from __future__ import annotations
from app.runner_contract import RunnerExecutionStats, RunnerResult
from app.execution_contract import ExecutionRequest
from app.runner_contract import RunnerExecutionStats, RunnerResult
from app.runtime_adapters import (
    ApiRuntimeAdapter,
    BrowserRuntimeAdapter,
    EmbeddedJsonRuntimeAdapter,
    HttpHtmlRuntimeAdapter,
)
from app.schemas_builder import ScraperBuildResult


class Agent4Runner:
    """
    Agent 4 executes the build result produced by Agent 3.

    Stage 1 adapterization:
    - Agent4Runner becomes a runtime dispatcher/router
    - concrete execution is delegated to runtime adapters
    - external contract stays unchanged: run(build_result) -> RunnerResult

    Current behavior is intentionally preserved:
    - supports deterministic HTML execution path
    - supports API execution path
    - supports explicit embedded JSON execution path
    - supports browser fallback
    - preserves warning/debug merge choreography
    """

    def __init__(self) -> None:
        self.adapters = {
            "http_html": HttpHtmlRuntimeAdapter(),
            "api": ApiRuntimeAdapter(),
            "embedded_json": EmbeddedJsonRuntimeAdapter(),
            "browser": BrowserRuntimeAdapter(),
        }

    def _build_execution_request(self, build_result: ScraperBuildResult) -> ExecutionRequest:
        config = build_result.config
        hints = build_result.runner_hints

        return ExecutionRequest(
            build_result=build_result,
            runtime_mode=config.runtime_mode,
            has_api_plan=config.api_extraction_plan is not None,
            has_embedded_candidates=bool(config.embedded_data_candidates),
            use_api_first=hints.use_api_first,
            use_embedded_json_first=hints.use_embedded_json_first,
            use_browser=hints.use_browser,
        )

    def _get_adapter(self, adapter_key: str):
        adapter = self.adapters.get(adapter_key)
        if adapter is None:
            raise RuntimeError(f"Runtime adapter '{adapter_key}' is not registered.")
        return adapter

    async def _execute(self, adapter_key: str, request: ExecutionRequest) -> RunnerResult:
        adapter = self._get_adapter(adapter_key)
        execution_result = await adapter.execute(request)
        return execution_result.runner_result

    def _result_is_usable(self, result: RunnerResult) -> bool:
        return result.status == "ok" and bool(result.raw_records)

    def _merge_debug_html_samples(self, *results: "RunnerResult | None") -> list[str]:
        merged: list[str] = []
        for result in results:
            if result is None:
                continue
            for item in getattr(result, "debug_html_samples", []) or []:
                if item and item not in merged:
                    merged.append(item)
        return merged

    def _unsupported_runtime_result(self, build_result: ScraperBuildResult, runtime_mode: str) -> RunnerResult:
        return RunnerResult(
            status="error",
            config=build_result.config,
            hints=build_result.runner_hints,
            raw_records=[],
            stats=RunnerExecutionStats(
                pages_fetched=0,
                listing_pages_processed=0,
                detail_pages_processed=0,
                records_extracted=0,
                errors_count=1,
            ),
            warnings=[f"Runtime mode '{runtime_mode}' is not implemented in Agent4Runner yet."],
            errors=[],
            visited_urls=[],
        )
    
    def _is_browser_runtime_unavailable_error(self, exc: Exception) -> bool:
        text = f"{type(exc).__name__}: {repr(exc)}".lower()

        return (
            isinstance(exc, NotImplementedError)
            or "create_subprocess_exec" in text
            or "playwright" in text and "notimplementederror" in text
            or "subprocess_exec" in text
        )    

    def _browser_runtime_unavailable_result(
        self,
        build_result: ScraperBuildResult,
        exc: Exception,
        *,
        requested_runtime: str,
    ) -> RunnerResult:
        return RunnerResult(
            status="error",
            config=build_result.config,
            hints=build_result.runner_hints,
            raw_records=[],
            stats=RunnerExecutionStats(
                pages_fetched=0,
                listing_pages_processed=0,
                detail_pages_processed=0,
                records_extracted=0,
                errors_count=1,
            ),
            warnings=[
                (
                    "Browser runtime is unavailable in the current environment. "
                    f"Requested runtime={requested_runtime}. "
                    "The pipeline should treat this as an environment/runtime constraint, "
                    "not as a normal extraction failure."
                )
            ],
            errors=[
                f"{type(exc).__name__}: {repr(exc)}"
            ],
            visited_urls=[],
            debug_html_samples=[],
        )

    async def _safe_execute_browser(self, request: ExecutionRequest) -> RunnerResult:
        try:
            return await self._execute("browser", request)
        except Exception as exc:
            if self._is_browser_runtime_unavailable_error(exc):
                return self._browser_runtime_unavailable_result(
                    request.build_result,
                    exc,
                    requested_runtime=request.runtime_mode,
                )
            raise

    async def _run_api_only(self, request: ExecutionRequest) -> RunnerResult:
        return await self._execute("api", request)

    async def _run_browser_only(self, request: ExecutionRequest) -> RunnerResult:
        return await self._safe_execute_browser(request)

    async def _run_hybrid_api_first(self, request: ExecutionRequest) -> RunnerResult:
        api_result = await self._execute("api", request)
        if self._result_is_usable(api_result):
            return api_result

        embedded_result = None
        if request.use_embedded_json_first or request.has_embedded_candidates:
            embedded_result = await self._execute("embedded_json", request)
            if self._result_is_usable(embedded_result):
                embedded_result.warnings = list(dict.fromkeys(
                    list(api_result.warnings)
                    + list(api_result.errors)
                    + list(embedded_result.warnings)
                ))
                embedded_result.debug_html_samples = self._merge_debug_html_samples(
                    api_result,
                    embedded_result,
                )
                return embedded_result

        html_result = await self._execute("http_html", request)
        if self._result_is_usable(html_result):
            html_result.warnings = list(dict.fromkeys(
                list(api_result.warnings)
                + list(api_result.errors)
                + list(html_result.warnings)
            ))
            html_result.debug_html_samples = self._merge_debug_html_samples(
                api_result,
                html_result,
            )
            return html_result

        browser_result = await self._safe_execute_browser(request)
        browser_result.warnings = list(dict.fromkeys(
            list(api_result.warnings)
            + list(api_result.errors)
            + list(html_result.warnings)
            + list(html_result.errors)
            + list(browser_result.warnings)
        ))
        browser_result.debug_html_samples = self._merge_debug_html_samples(
            api_result,
            html_result,
            browser_result,
        )
        return browser_result

    async def _run_http_like(self, request: ExecutionRequest) -> RunnerResult:
        embedded_result = None

        if request.use_embedded_json_first or request.has_embedded_candidates:
            embedded_result = await self._execute("embedded_json", request)
            if self._result_is_usable(embedded_result):
                return embedded_result

        html_result = await self._execute("http_html", request)
        if self._result_is_usable(html_result):
            if embedded_result is not None:
                html_result.warnings = list(dict.fromkeys(
                    list(embedded_result.warnings)
                    + list(embedded_result.errors)
                    + list(html_result.warnings)
                ))
                html_result.debug_html_samples = self._merge_debug_html_samples(
                    embedded_result,
                    html_result,
                )
            return html_result

        if request.use_browser or request.runtime_mode == "hybrid":
            browser_result = await self._safe_execute_browser(request)
            browser_warnings = list(browser_result.warnings)

            if embedded_result is not None:
                browser_warnings = (
                    list(embedded_result.warnings)
                    + list(embedded_result.errors)
                    + browser_warnings
                )

            browser_warnings = (
                list(html_result.warnings)
                + list(html_result.errors)
                + browser_warnings
            )

            browser_warnings = [
                warning
                for warning in browser_warnings
                if not str(warning).startswith("No listing records extracted from ")
            ]

            browser_result.warnings = list(dict.fromkeys(browser_warnings))
            browser_result.debug_html_samples = self._merge_debug_html_samples(
                embedded_result,
                html_result,
                browser_result,
            )
            return browser_result

        html_result.debug_html_samples = self._merge_debug_html_samples(
            embedded_result,
            html_result,
        )
        return html_result

    async def run(self, build_result: ScraperBuildResult) -> RunnerResult:
        request = self._build_execution_request(build_result)
        runtime_mode = request.runtime_mode

        if runtime_mode == "api":
            return await self._run_api_only(request)

        if runtime_mode == "browser":
            return await self._run_browser_only(request)

        if runtime_mode == "hybrid" and request.has_api_plan and request.use_api_first:
            return await self._run_hybrid_api_first(request)

        if runtime_mode in ("http", "hybrid"):
            return await self._run_http_like(request)

        return self._unsupported_runtime_result(build_result, runtime_mode)
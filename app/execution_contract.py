from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.runner_contract import RunnerResult
from app.schemas_builder import ScraperBuildResult


@dataclass(slots=True)
class ExecutionRequest:
    build_result: ScraperBuildResult
    runtime_mode: str
    has_api_plan: bool
    has_embedded_candidates: bool
    use_api_first: bool
    use_embedded_json_first: bool
    use_browser: bool


@dataclass(slots=True)
class ExecutionResult:
    adapter_name: str
    runner_result: RunnerResult


class RuntimeAdapter(ABC):
    adapter_name: str

    @abstractmethod
    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        raise NotImplementedError
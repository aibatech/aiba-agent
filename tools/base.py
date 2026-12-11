from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Callable
@dataclass
class ToolResult:
    ok: bool; output: Any=None; error: str|None=None
    verified: bool|None=None
    dispatched: bool|None=None
    evidence: dict|None=None
    @property
    def outcome(self):
        if self.ok and self.verified is True:return 'verified_success'
        if self.verified is False:return 'failed'
        if self.ok:return 'reported_success'
        return 'unknown' if self.dispatched is True else 'failed'
@dataclass
class Tool:
    name: str; description: str; handler: Callable[...,ToolResult]; parameters: dict[str,Any]
    verifier: Callable[[dict[str,Any], ToolResult], bool]|None = None
    # Trusted handlers with destination-dependent authority consume their own
    # exact grant. Static tool registration only; never a model argument.
    handles_approval: bool = False
    def run(self,**kwargs:Any)->ToolResult:
        try:return self.handler(**kwargs)
        except Exception as exc:return ToolResult(False,error=f'{type(exc).__name__}: {exc}')

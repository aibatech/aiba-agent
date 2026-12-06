"""Capability-explicit adapter contract; no assumed MCP task semantics."""
from typing import Protocol
from supervision.store import WorkforceStore

class AgentTerminalError(RuntimeError):
    """A documented adapter observed a terminal failure, rather than a lost response."""
    def __init__(self, state):
        if state not in {'failed','cancelled'}: raise ValueError('Terminal state required')
        super().__init__('Remote operation terminated')
        self.state=state

class HealthAdapter(Protocol):
    def check_health(self, *, timeout_seconds: float) -> bool:
        """Perform bounded connectivity check. Never return task verification."""
        ...

def poll_health(store: WorkforceStore, owner: str, workspace: str, agent_id: str,
                adapter: HealthAdapter, event_id: str, timeout_seconds: float = 10):
    if not 0 < timeout_seconds <= 60: raise ValueError('Bounded timeout required')
    agent = next((a for a in store.agents(owner, workspace) if a['id'] == agent_id), None)
    if not agent or not agent['enabled']: raise PermissionError('Agent unavailable')
    if 'health' not in agent['capabilities']: raise ValueError('Health monitoring unsupported')
    generation = agent['generation']
    try:
        healthy = adapter.check_health(timeout_seconds=timeout_seconds)
        if type(healthy) is not bool: raise ValueError('Boolean health result required')
    except Exception:
        healthy = False  # Never persist provider errors, which can contain credentials.
    return store.observe(owner, workspace, agent_id, generation, event_id, healthy,
                         source='independently_observed')

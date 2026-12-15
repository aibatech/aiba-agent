"""Durable workforce inventory and deterministic, evidence-labeled monitoring.

Owner/workspace values must come from a trusted local operator or authenticated
bridge. This store is not an authentication boundary for remote agent payloads.
"""
from __future__ import annotations
import json
import time
import uuid
from pathlib import Path
from supervision.database import connect

CAPABILITIES = frozenset({'health', 'discovery', 'submit', 'status', 'results',
                          'cancel', 'events', 'cost', 'history'})

def expertise_tags(value):
    if not isinstance(value,list) or len(value)>24 or any(not isinstance(tag,str) or not 1<=len(tag.strip())<=64 for tag in value):
        raise ValueError('Use up to 24 bounded expertise tags')
    return sorted({tag.strip().casefold() for tag in value})


class WorkforceStore:
    def __init__(self, path: Path):
        self.path = path
        with connect(path) as db:
            db.execute('''CREATE TABLE IF NOT EXISTS workforce_agents(
                owner TEXT NOT NULL, workspace TEXT NOT NULL, id TEXT NOT NULL,
                name TEXT NOT NULL, role TEXT NOT NULL, integration TEXT NOT NULL,
                capabilities TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
                generation INTEGER NOT NULL DEFAULT 1, last_success REAL,
                health TEXT NOT NULL DEFAULT 'unknown',expertise TEXT NOT NULL DEFAULT '[]',
                PRIMARY KEY(owner,workspace,id))''')
            db.execute('''CREATE TABLE IF NOT EXISTS workforce_events(
                owner TEXT NOT NULL, workspace TEXT NOT NULL, agent_id TEXT NOT NULL,
                event_id TEXT NOT NULL, kind TEXT NOT NULL, source TEXT NOT NULL,
                observed_at REAL NOT NULL, PRIMARY KEY(owner,workspace,agent_id,event_id))''')

            if 'expertise' not in {r[1] for r in db.execute('PRAGMA table_info(workforce_agents)')}:
                db.execute('BEGIN IMMEDIATE')
                if 'expertise' not in {r[1] for r in db.execute('PRAGMA table_info(workforce_agents)')}:
                    db.execute("ALTER TABLE workforce_agents ADD COLUMN expertise TEXT NOT NULL DEFAULT '[]'")

    @staticmethod
    def _scope(owner, workspace):
        if not isinstance(owner, str) or not owner.strip() or not isinstance(workspace, str) or not workspace.strip():
            raise ValueError('Explicit owner and workspace required')

    def register(self, owner, workspace, name, role, integration, capabilities, expertise=None):
        self._scope(owner, workspace)
        if not all(isinstance(v, str) and 0 < len(v.strip()) <= 200 for v in (name, role, integration)):
            raise ValueError('Bounded name, role and integration required')
        if not isinstance(capabilities, list) or any(c not in CAPABILITIES for c in capabilities):
            raise ValueError('Unsupported adapter capability')
        agent_id = uuid.uuid4().hex
        with connect(self.path) as db:
            db.execute('INSERT INTO workforce_agents(owner,workspace,id,name,role,integration,capabilities,expertise) VALUES(?,?,?,?,?,?,?,?)',
                       (owner, workspace, agent_id, name, role, integration, json.dumps(sorted(set(capabilities))),json.dumps(expertise_tags([] if expertise is None else expertise))))
        return agent_id

    def agents(self, owner, workspace):
        self._scope(owner, workspace)
        with connect(self.path) as db:
            rows = db.execute('SELECT id,name,role,integration,capabilities,enabled,generation,last_success,health,expertise FROM workforce_agents WHERE owner=? AND workspace=? ORDER BY name,id', (owner, workspace)).fetchall()
        keys = ('id','name','role','integration','capabilities','enabled','generation','last_success','health','expertise')
        result = []
        for row in rows:
            item = dict(zip(keys, row)); item['capabilities'] = json.loads(item['capabilities'])
            item['expertise']=json.loads(item['expertise'])
            result.append(item)
        return result

    def set_expertise(self,owner,workspace,agent_id,tags):
        with connect(self.path) as db:
            changed=db.execute('UPDATE workforce_agents SET expertise=? WHERE owner=? AND workspace=? AND id=?',
                               (json.dumps(expertise_tags(tags)),owner,workspace,agent_id)).rowcount
            if not changed:raise ValueError('Owned agent required')

    def set_enabled(self, owner, workspace, agent_id, enabled):
        self._scope(owner, workspace)
        if type(enabled) is not bool: raise ValueError('Boolean enabled required')
        with connect(self.path) as db:
            if not db.execute('UPDATE workforce_agents SET enabled=?,generation=generation+1,health=? WHERE owner=? AND workspace=? AND id=?',
                              (int(enabled), 'unknown' if enabled else 'disabled', owner, workspace, agent_id)).rowcount:
                raise KeyError('Agent unavailable')

    def observe(self, owner, workspace, agent_id, generation, event_id, healthy, source='agent_reported'):
        """Record only bounded health metadata, never arbitrary agent text/secrets.

        Independent connectivity observations must be supplied by a trusted
        adapter runner; they do not verify task completion or capabilities.
        """
        self._scope(owner, workspace)
        if source not in {'agent_reported','independently_observed'} or type(healthy) is not bool:
            raise ValueError('Invalid health observation')
        if not isinstance(event_id, str) or not 1 <= len(event_id) <= 128:
            raise ValueError('Bounded event identity required')
        stamp = time.time()
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT enabled,generation FROM workforce_agents WHERE owner=? AND workspace=? AND id=?', (owner, workspace, agent_id)).fetchone()
            if not row or not row[0] or row[1] != generation:
                raise PermissionError('Disabled, missing or stale agent generation')
            changed = db.execute('INSERT OR IGNORE INTO workforce_events VALUES(?,?,?,?,?,?,?)',
                                (owner, workspace, agent_id, event_id, 'healthy' if healthy else 'unavailable', source, stamp)).rowcount
            if changed and source == 'independently_observed':
                db.execute('UPDATE workforce_agents SET health=?,last_success=CASE WHEN ? THEN ? ELSE last_success END WHERE owner=? AND workspace=? AND id=?',
                           ('healthy' if healthy else 'unavailable', healthy, stamp, owner, workspace, agent_id))
        return bool(changed)

    def briefing(self, owner, workspace, stale_seconds=300):
        if not 1 <= stale_seconds <= 86400: raise ValueError('Invalid monitoring interval')
        stamp = time.time(); agents = self.agents(owner, workspace)
        for agent in agents:
            if agent['enabled'] and agent['last_success'] is not None and stamp-agent['last_success'] > stale_seconds:
                agent['health'] = 'stale'
            agent['visibility'] = 'declared capabilities; task activity unknown'
        with connect(self.path) as db:
            events = db.execute('SELECT agent_id,event_id,kind,source,observed_at FROM workforce_events WHERE owner=? AND workspace=? ORDER BY observed_at DESC LIMIT 100', (owner, workspace)).fetchall()
        return {'agents': agents, 'recent_evidence': [dict(zip(('agent_id','event_id','kind','source','observed_at'), row)) for row in events],
                'decisions': [{'agent_id': a['id'], 'reason': a['health']} for a in agents if a['enabled'] and a['health'] in {'unknown','stale','unavailable'}],
                'limits': 'No assignment, cost or completion visibility is inferred from connectivity.'}

    def delete_scope(self, owner, workspace):
        """Explicit local operator deletion; retained backups require separate erasure."""
        self._scope(owner, workspace)
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            for table,statement in (('workforce_objective_targets','DELETE FROM workforce_objective_targets WHERE owner=? AND workspace=?'),('workforce_costs','DELETE FROM workforce_costs WHERE owner=? AND workspace=?'),('workforce_interventions','DELETE FROM workforce_interventions WHERE owner=? AND workspace=?'),('workforce_requirements','DELETE FROM workforce_requirements WHERE owner=? AND workspace=?'),('workforce_limits','DELETE FROM workforce_limits WHERE owner=? AND workspace=?'),('workforce_operations','DELETE FROM workforce_operations WHERE owner=? AND workspace=?'),('workforce_versions','DELETE FROM workforce_versions WHERE owner=? AND workspace=?'),('workforce_reviews','DELETE FROM workforce_reviews WHERE owner=? AND workspace=?'),('workforce_artifacts','DELETE FROM workforce_artifacts WHERE owner=? AND workspace=?'),('workforce_deadlines','DELETE FROM workforce_deadlines WHERE owner=? AND workspace=?'),('workforce_alerts','DELETE FROM workforce_alerts WHERE owner=? AND workspace=?'),('workforce_grants','DELETE FROM workforce_grants WHERE owner=? AND workspace=?'),('workforce_attempt_history','DELETE FROM workforce_attempt_history WHERE owner=? AND workspace=?'),('workforce_attempts','DELETE FROM workforce_attempts WHERE owner=? AND workspace=?'),('workforce_contracts','DELETE FROM workforce_contracts WHERE owner=? AND workspace=?'),('workforce_policy','DELETE FROM workforce_policy WHERE owner=? AND workspace=?'),('workforce_assignments','DELETE FROM workforce_assignments WHERE owner=? AND workspace=?'),('workforce_objectives','DELETE FROM workforce_objectives WHERE owner=? AND workspace=?')):
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                    db.execute(statement,(owner,workspace))
            db.execute('DELETE FROM workforce_events WHERE owner=? AND workspace=?', (owner, workspace))
            db.execute('DELETE FROM workforce_agents WHERE owner=? AND workspace=?', (owner, workspace))
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='approval_challenges'").fetchone():
                principal=json.dumps(['supervision',owner,workspace],separators=(',',':'))
                db.execute('DELETE FROM approval_challenges WHERE principal=?',(principal,))

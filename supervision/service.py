"""Primary-runtime supervision: event wakes, bounded polling and exact durable grants.

No model calls, vendor endpoint discovery, automatic replay or implicit authority.
The existing runtime and profile leases remain the dispatch/recovery boundaries.
"""
from concurrent.futures import ThreadPoolExecutor, wait
import hashlib
import json
import time
from threading import Event, Thread
from approvals.manager import ApprovalManager
from models.credentials import CredentialCipher
from operations.maintenance import ProfileLease
from supervision.adapter_config import build_adapter, load_config
from supervision.approval_bridge import ApprovalInbox
from supervision.assignments import AssignmentStore
from supervision.database import connect
from supervision.runtime import Supervisor
from supervision.store import WorkforceStore

_SCOPES_PER_TICK=8


class SupervisionService:
    def __init__(self, path, events, permitted=lambda:True, interval=5, max_workers=4,
                 runtime=None, approval_inbox=None, configured_adapters=None, scope=None):
        if not .1<=interval<=3600 or type(max_workers) is not int or not 1<=max_workers<=16:
            raise ValueError('Bounded supervision settings required')
        self.path=path; self.events=events; self.permitted=permitted; self.interval=interval
        self.approvals=runtime.approvals if runtime is not None else ApprovalManager(interactive=False)
        self.runtime=runtime if runtime is not None else Supervisor(AssignmentStore(WorkforceStore(path)),self.approvals,dispatch_guard=permitted)
        self.inbox=approval_inbox if approval_inbox is not None else ApprovalInbox(path,CredentialCipher())
        self.configured_adapters=dict(configured_adapters) if configured_adapters is not None else None
        if scope is not None:
            WorkforceStore._scope(*scope)
        self.scope=scope
        self.local_cursor=('', '')
        self.configuration_unavailable=False
        self.stop_event=Event(); self.wake_event=Event(); self.thread=None
        self.pool=ThreadPoolExecutor(max_workers=max_workers,thread_name_prefix='aiba-workforce')
        self.max_workers=max_workers; self.jobs={}; self.digests={}; self.cursor=0; self.group_cursor=0
        events.subscribe('workforce_changed',lambda _:self.wake_event.set())

    def start(self):
        if self.thread is None:
            self.thread=Thread(target=self._run,name='aiba-supervision',daemon=True); self.thread.start()

    def _run(self):
        with ProfileLease(self.path.parent,runtime=True):
            while not self.stop_event.is_set():
                self.wake_event.clear()
                try:self.tick()
                except Exception:
                    # Errors may include credentials or artifact contents. Publish shape only.
                    self.events.publish('workforce_service_status',status='attention_required')
                until=time.monotonic()+self.interval
                while not self.stop_event.is_set():
                    remaining=until-time.monotonic()
                    if remaining<=0 or self.wake_event.wait(min(.25,remaining)):break

    def _configuration(self):
        if self.configured_adapters is not None:return self.configured_adapters
        path=self.path.parent/'workforce-adapters.json'
        if not path.exists():return {}
        config=load_config(path)
        if not isinstance(config,dict) or len(config)>100:raise ValueError('Bounded owner adapter map required')
        result={}
        for key,value in config.items():
            scope=json.loads(key)
            if not isinstance(scope,list) or len(scope)!=3 or any(not isinstance(s,str) or not 1<=len(s)<=128 for s in scope):
                raise ValueError('Owner, workspace and agent ID configuration required')
            if tuple(scope) in result:raise ValueError('Duplicate owner/workspace/agent configuration')
            result[tuple(scope)]=build_adapter(value)
        return result

    def _dispatch(self, owner, workspace, aid, adapter):
        if not self.permitted() or self.stop_event.is_set():return
        fingerprint=ApprovalManager.action_fingerprint('supervision_dispatch',self.runtime.operation(owner,workspace,aid))
        if not self.inbox.available(owner,workspace,aid,fingerprint):return
        with self.inbox.scope(self.approvals,owner,workspace,aid):
            # Claim resources before consuming a grant, so concurrent eligible work
            # cannot spend another assignment's approval while racing for capacity.
            self.runtime.dispatch(owner,workspace,aid,adapter)

    def _cancel_if_granted(self, owner, workspace, aid, attempt, adapter):
        operation={'owner':owner,'workspace':workspace,'action':'cancel',
                   'payload':{'assignment_id':aid,'attempt':attempt},'adapter_binding':getattr(adapter,'binding',None)}
        with self.inbox.scope(self.approvals,owner,workspace,aid):
            if self.approvals.approve_exact('workforce_action',operation,'Cancel this exact workforce operation'):
                self.runtime.cancel(owner,workspace,aid,attempt,adapter)
                return True
        return False

    def _local_groups(self):
        """Bounded keyset rotation over durable work, independent of adapters."""
        if self.scope is not None:return [self.scope]
        with connect(self.path) as db:
            def read(after):
                return db.execute("""SELECT owner,workspace FROM (
                    SELECT owner,workspace FROM workforce_objectives WHERE (owner,workspace)>(?,?)
                    UNION
                    SELECT owner,workspace FROM workforce_attempts WHERE (owner,workspace)>(?,?)
                        AND state IN ('authorizing','in_progress','unknown','cancellation_requested')
                    ) ORDER BY owner,workspace LIMIT ?""",
                    (*after,*after,_SCOPES_PER_TICK)).fetchall()
            groups=read(self.local_cursor)
            if not groups and self.local_cursor!=('', ''):
                groups=read(('', ''))
        self.local_cursor=groups[-1] if groups else ('', '')
        return groups

    def _available_configuration(self):
        try:
            configured=self._configuration()
        except (OSError,ValueError,TypeError):
            if not self.configuration_unavailable:
                self.events.publish('workforce_service_status',status='adapter_configuration_unavailable')
            self.configuration_unavailable=True
            return {}
        if self.configuration_unavailable:
            self.events.publish('workforce_service_status',status='adapter_configuration_restored')
        self.configuration_unavailable=False
        if self.scope is not None:
            return {key:adapter for key,adapter in configured.items() if key[:2]==self.scope}
        return configured

    def tick(self):
        for key,future in list(self.jobs.items()):
            if future.done():
                try:future.result()
                except Exception:pass  # Runtime persisted uncertain effects; never replay here.
                del self.jobs[key]
        if not self.permitted() or self.stop_event.is_set():return
        configured=self._available_configuration()
        groups=self._local_groups()
        configured_groups=sorted({(o,w) for o,w,_ in configured})
        if configured_groups:
            offset=self.group_cursor%len(configured_groups)
            groups.extend((configured_groups[offset:]+configured_groups[:offset])[:_SCOPES_PER_TICK])
            self.group_cursor+=min(_SCOPES_PER_TICK,len(configured_groups))
        # At most two network observations per tick. Round-robin avoids starving large registries.
        targets=sorted(configured)
        selected=[targets[(self.cursor+i)%len(targets)] for i in range(min(2,len(targets)))] if targets else []
        self.cursor+=len(selected)
        groups=list(dict.fromkeys([*groups,*(scope[:2] for scope in selected)]))
        for owner,workspace in groups:
            self.runtime.recover(owner,workspace)
            if (owner,workspace) not in configured_groups:
                self.runtime.monitor(owner,workspace)
                self._brief(owner,workspace)
                continue  # No network calls, grants, or replay without a configured adapter.
            agents={a['id']:a for a in self.runtime.assignments.workforce.agents(owner,workspace)}
            for scope in selected:
                if scope[:2]!=(owner,workspace):continue
                agent=agents.get(scope[2]); adapter=configured[scope]
                if not agent or not agent['enabled']:continue
                try:self._observe(owner,workspace,agent,adapter)
                except (OSError,ValueError,RuntimeError,PermissionError):
                    self.events.publish('workforce_observation',owner=owner,workspace=workspace,agent_id=agent['id'],status='unavailable')
            self.runtime.monitor(owner,workspace)
            for item in self.runtime.assignments.ready(owner,workspace):
                key=(owner,workspace,item['id'])
                if len(self.jobs)>=self.max_workers:break
                adapter=configured.get((owner,workspace,item['agent_id']))
                if adapter is None or key in self.jobs or not self.runtime.eligibility(owner,workspace,item['id'])['eligible']:continue
                # Missing approval must leave work pending, not manufacture blocked attempts.
                fingerprint=ApprovalManager.action_fingerprint('supervision_dispatch',self.runtime.operation(owner,workspace,item['id']))
                if not self.inbox.available(owner,workspace,item['id'],fingerprint):continue
                future=self.pool.submit(self._dispatch,owner,workspace,item['id'],adapter)
                self.jobs[key]=future
                future.add_done_callback(lambda _:self.wake_event.set())
            self._brief(owner,workspace)

    def _observe(self, owner, workspace, agent, adapter):
        with connect(self.path) as db:
            active=db.execute("SELECT assignment_id,token FROM workforce_attempts WHERE owner=? AND workspace=? AND state IN ('unknown','in_progress','cancellation_requested') AND assignment_id IN (SELECT id FROM workforce_assignments WHERE owner=? AND workspace=? AND agent_id=?) ORDER BY started LIMIT 1",(owner,workspace,owner,workspace,agent['id'])).fetchone()
        if active:
            aid,attempt=active
            controlled=self._cancel_if_granted(owner,workspace,aid,attempt,adapter)
            if not controlled and (owner,workspace,aid) not in self.jobs and 'status' in agent['capabilities'] and callable(getattr(adapter,'status',None)):
                self.runtime.reconcile(owner,workspace,aid,attempt,adapter)
        elif 'health' in agent['capabilities'] and callable(getattr(adapter,'check_health',None)):
            try:healthy=adapter.check_health(timeout_seconds=2)
            except Exception:healthy=False
            if type(healthy) is not bool:healthy=False
            self.runtime.assignments.workforce.observe(owner,workspace,agent['id'],agent['generation'],
                f"poll:{int(time.time()//60)}:{agent['generation']}:{bool(healthy)}",bool(healthy),'independently_observed')

    def _brief(self, owner, workspace):
        report=self.runtime.report(owner,workspace)
        summary={'owner':owner,'workspace':workspace,'status_counts':report['status_counts'],
                 'policy':report['policy'],'attention':report['actionable_recommendations'],
                 'objectives':[{k:o[k] for k in ('id','priority','assignments','verified')} for o in report['objectives']],
                 'agents':[{k:a[k] for k in ('id','health','enabled')} for a in report['agent_visibility']['agents']]}
        digest=hashlib.sha256(json.dumps(summary,sort_keys=True).encode()).hexdigest()
        if self.digests.get((owner,workspace))!=digest:
            self.digests[(owner,workspace)]=digest
            self.events.publish('workforce_briefing',**summary)

    def stop(self, timeout=5):
        self.stop_event.set(); self.wake_event.set()
        if self.thread is not None:self.thread.join(timeout)
        self.pool.shutdown(wait=False,cancel_futures=True)
        jobs=list(self.jobs.values())
        if jobs:wait(jobs,timeout=timeout)
        return not (self.thread and self.thread.is_alive()) and all(f.done() for f in list(self.jobs.values()))

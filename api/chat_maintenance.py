"""Exact standalone owner controls, deliberately outside the model tool surface."""
from hashlib import sha256
import re
from threading import Lock

from approvals.manager import ApprovalManager
from updates.chat_maintenance import GITHUB_MANIFEST
from updates.manager import UpdateError, UpdateFeedMissing
from updates.publisher import canonical_manifest


def install_chat_maintenance(app, agent, authorize, approval_store, owner):
    from fastapi import BackgroundTasks, Header, HTTPException
    from fastapi.responses import JSONResponse
    from pydantic import BaseModel, Field

    class MaintenanceIn(BaseModel):
        model_config = {'extra': 'forbid'}
        conversation_id: str = Field(min_length=1, max_length=240)
        approved_tools: list[str] = Field(default_factory=list, max_length=1)

    lock = Lock()

    @app.get('/v1/customer/maintenance')
    def status(authorization: str | None = Header(default=None)):
        authorize(authorization)
        maintenance = getattr(app.state, 'chat_maintenance', None)
        migrations = agent.migrations.status()
        return JSONResponse({'enabled': maintenance is not None, 'boot': maintenance.boot if maintenance else None,
                             'ready': all(row['ready'] for row in migrations),
                             'version': agent.updates.current_version},headers={'Cache-Control':'no-store'})

    @app.post('/v1/customer/maintenance')
    def maintenance_action(body: MaintenanceIn, tasks: BackgroundTasks, authorization: str | None = Header(default=None)):
        authorize(authorization)
        if not re.fullmatch(r'[A-Za-z0-9._:@+-]{1,240}', body.conversation_id):
            raise HTTPException(400, 'Invalid conversation identifier')
        runtime = getattr(app.state, 'chat_maintenance', None)
        if runtime is None:
            raise HTTPException(409, 'Chat maintenance requires the native AIBA launcher. Container updates use the container manager.')
        if not lock.acquire(blocking=False):
            raise HTTPException(409, 'Maintenance is already being prepared. Check the current state before retrying.')
        try:
            if runtime.update_scheduled:
                raise HTTPException(409, 'An update is already scheduled.')
            current = agent.updates.current_version
            updater = runtime.updater()
            try:
                candidate = updater.check(persist=False)
                manifest = candidate.get('manifest')
            except UpdateFeedMissing:
                if not body.approved_tools and updater.manifest_url == GITHUB_MANIFEST:
                    return {'status': 'complete', 'result': 'No signed update is published in AIBA’s GitHub Releases yet.'}
                raise HTTPException(409, 'The update is no longer available. Check the release feed and try again.') from None
            except (UpdateError, ValueError, OSError):
                raise HTTPException(409, 'A trusted release could not be verified. No restart or update was scheduled.') from None
            if not manifest:
                if body.approved_tools:
                    raise HTTPException(409, 'The release changed or is no longer available. Start a new update check.')
                return {'status': 'complete', 'result': 'No newer signed release is available.'}
            target = manifest['version']
            binding = {'boot': runtime.boot, 'conversation': body.conversation_id, 'version': current,
                       'release': sha256(canonical_manifest(manifest)).hexdigest()}
            reason = f'Install signed AIBA {target} (commit {manifest["commit"][:12]}) and restart. Keep memory, chat history, and settings.'
            tool = 'aiba_update'
            fingerprint = ApprovalManager.action_fingerprint(tool, binding)
            if not body.approved_tools:
                token = approval_store.issue(owner, fingerprint)
                return {'status': 'approval_required', 'approval_required': [{
                    'tool': tool, 'reason': reason, 'fingerprint': fingerprint,
                    'approval_token': token, 'expires_in_seconds': 300}]}
            if not approval_store.consume(body.approved_tools[0], owner, fingerprint):
                raise HTTPException(409, 'Approval expired, was already used, or does not match this request. Start again.')
            try:
                result = updater.stage(manifest)
                if not result.get('staged') or result.get('staged_version') != target:
                    raise UpdateError('Stage did not produce the approved release')
            except (UpdateError, ValueError, OSError):
                raise HTTPException(409, 'The approved release could not be staged. AIBA was not restarted.') from None
            agent.audit.record('chat_maintenance_requested', action='update')
            runtime.update_scheduled = True
            tasks.add_task(runtime.stop_server)  # Send the acceptance response before shutdown.
            return {'status': 'restarting', 'boot': runtime.boot, 'expected_version': target,
                    'result': 'Signed update staged. Waiting for AIBA to come back on the approved version.'}
        finally:
            lock.release()

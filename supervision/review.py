"""Immutable artifact versions and explicit trusted owner review.

Callers supply identity from authenticated context or the trusted local CLI.
Worker narratives and model assessments never call the approval path directly.
"""
from pathlib import Path
from supervision.assignments import AssignmentStore
import hashlib
import time
from supervision.database import connect


class ReviewLifecycle:
    path: Path
    assignments: AssignmentStore
    def outcome(self,owner,workspace,assignment_id):
        """Current attempt evidence only; a worker's completion flag is a report."""
        self.assignments.workforce._scope(owner,workspace)
        with connect(self.path) as db:
            attempt=db.execute('SELECT token,state FROM workforce_attempts WHERE owner=? AND workspace=? AND assignment_id=?',
                               (owner,workspace,assignment_id)).fetchone()
        if not attempt:return {'outcome':'unknown','source':'no_attempt'}
        token,state=attempt
        versions=[v for v in self.artifacts(owner,workspace,assignment_id) if v['attempt']==token]
        evidence={'outcome':'unknown','attempt':token,'source':'remote_report'}
        if state=='verified_complete' and len(versions)==1:
            version=versions[0]
            if version['integrity_valid'] and version['decision']=='accepted':
                evidence.update(outcome='verified_success',source='artifact_sha256' if version['reviewer']=='validator:sha256' else 'owner_review',version=version['version'],sha256=version['sha256'])
        elif state=='awaiting_review':evidence['outcome']='reported_success'
        elif state in {'failed','rejected','revision_requested','cancelled','blocked'}:evidence['outcome']='failed'
        elif state=='in_progress':evidence['outcome']='attempted'
        return evidence
    def _init_reviews(self, db):
        db.execute('''CREATE TABLE IF NOT EXISTS workforce_versions(
            owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
            attempt TEXT NOT NULL,version INTEGER NOT NULL,producer TEXT NOT NULL,
            sha256 TEXT NOT NULL,content BLOB NOT NULL,submitted REAL NOT NULL,
            PRIMARY KEY(owner,workspace,assignment_id,version),UNIQUE(attempt))''')
        db.execute('''CREATE TABLE IF NOT EXISTS workforce_reviews(
            owner TEXT NOT NULL,workspace TEXT NOT NULL,assignment_id TEXT NOT NULL,
            attempt TEXT NOT NULL,version INTEGER NOT NULL,sha256 TEXT NOT NULL,
            reviewer TEXT NOT NULL,decision TEXT NOT NULL,reason TEXT NOT NULL,
            decided REAL NOT NULL,PRIMARY KEY(owner,workspace,assignment_id,version))''')

    def _store_version(self, db, owner, workspace, aid, attempt, producer, artifact, state):
        digest=hashlib.sha256(artifact).hexdigest()
        version=db.execute('SELECT COALESCE(MAX(version),0)+1 FROM workforce_versions WHERE owner=? AND workspace=? AND assignment_id=?',(owner,workspace,aid)).fetchone()[0]
        db.execute('INSERT INTO workforce_versions VALUES(?,?,?,?,?,?,?,?,?)',
                   (owner,workspace,aid,attempt,version,producer,digest,artifact,time.time()))
        if state in {'verified_complete','failed'}:
            accepted=state=='verified_complete'
            db.execute('INSERT INTO workforce_reviews VALUES(?,?,?,?,?,?,?,?,?,?)',
                       (owner,workspace,aid,attempt,version,digest,'validator:sha256','accepted' if accepted else 'rejected','Exact owner-reviewed complete-artifact hash matched' if accepted else 'Complete-artifact hash mismatch',time.time()))
            if accepted: db.execute('INSERT OR REPLACE INTO workforce_artifacts VALUES(?,?,?,?,?)',(owner,workspace,aid,digest,artifact))
        return version

    def artifacts(self, owner, workspace, assignment_id, include_content=False):
        """Scoped inspection, explicitly marks content as untrusted data."""
        self.assignments.workforce._scope(owner,workspace)
        with connect(self.path) as db:
            rows=db.execute('''SELECT v.attempt,v.version,v.producer,v.sha256,v.submitted,
                r.reviewer,r.decision,r.reason,v.content FROM workforce_versions v
                LEFT JOIN workforce_reviews r ON v.owner=r.owner AND v.workspace=r.workspace
                AND v.assignment_id=r.assignment_id AND v.version=r.version
                WHERE v.owner=? AND v.workspace=? AND v.assignment_id=? ORDER BY v.version''',
                (owner,workspace,assignment_id)).fetchall()
        import base64
        output=[]
        for row in rows:
            item: dict=dict(zip(('attempt','version','producer','sha256','submitted','reviewer','decision','reason'),row[:8]))
            item['submission_state']='submitted'
            item['review_state']=item['decision'] or 'awaiting_review'
            item['integrity_valid']=hashlib.sha256(row[8]).hexdigest()==row[3]
            if include_content: item['untrusted_artifact_base64']=base64.b64encode(row[8]).decode()
            output.append(item)
        return output

    def review(self, owner, workspace, assignment_id, attempt, version, sha256, decision, reason, *, reviewer):
        """Exact current attempt/version only; call after explicit owner approval."""
        self.assignments.workforce._scope(owner,workspace)
        if reviewer!=owner or decision not in {'accepted','rejected','revision_requested'}:
            raise PermissionError('Explicit owner review required')
        if type(version) is not int or not isinstance(reason,str) or not 1<=len(reason.strip())<=2000:
            raise ValueError('Exact version and bounded review reason required')
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('''SELECT v.content,v.producer FROM workforce_versions v
                JOIN workforce_attempts t ON v.owner=t.owner AND v.workspace=t.workspace
                AND v.assignment_id=t.assignment_id AND v.attempt=t.token
                JOIN workforce_assignments a ON v.owner=a.owner AND v.workspace=a.workspace AND v.assignment_id=a.id
                WHERE v.owner=? AND v.workspace=? AND v.assignment_id=? AND v.attempt=?
                AND v.version=? AND v.sha256=? AND t.state='awaiting_review' AND a.status='awaiting_review' ''',
                (owner,workspace,assignment_id,attempt,version,sha256)).fetchone()
            if not row: raise ValueError('Current submitted attempt and exact artifact version required')
            if row[1]==reviewer: raise PermissionError('Producer cannot approve its own work')
            if hashlib.sha256(row[0]).hexdigest()!=sha256: raise ValueError('Artifact integrity failure')
            db.execute('INSERT INTO workforce_reviews VALUES(?,?,?,?,?,?,?,?,?,?)',
                       (owner,workspace,assignment_id,attempt,version,sha256,reviewer,decision,reason,time.time()))
            state='verified_complete' if decision=='accepted' else decision
            db.execute('UPDATE workforce_attempts SET state=? WHERE token=?',(state,attempt))
            db.execute('UPDATE workforce_assignments SET status=? WHERE owner=? AND workspace=? AND id=?',(state,owner,workspace,assignment_id))
            if decision=='accepted':
                db.execute('INSERT OR REPLACE INTO workforce_artifacts VALUES(?,?,?,?,?)',(owner,workspace,assignment_id,sha256,row[0]))
        return {'status':state,'decision':decision,'attempt':attempt,'version':version,'sha256':sha256}

    def revise(self, owner, workspace, assignment_id, attempt):
        """Owner-authorized new attempt after terminal review; no unknown replay."""
        with connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("SELECT token,state,started,deadline FROM workforce_attempts WHERE owner=? AND workspace=? AND assignment_id=? AND token=? AND state IN ('revision_requested','rejected')",(owner,workspace,assignment_id,attempt)).fetchone()
            if not row: raise ValueError('Exact rejected or revision-requested attempt required')
            db.execute('INSERT INTO workforce_attempt_history VALUES(?,?,?,?,?,?,?)',(owner,workspace,assignment_id,*row))
            db.execute('DELETE FROM workforce_attempts WHERE token=?',(attempt,))
            db.execute("UPDATE workforce_assignments SET status='assigned' WHERE owner=? AND workspace=? AND id=?",(owner,workspace,assignment_id))
        return {'status':'assigned','approval':'Fresh exact dispatch approval required'}

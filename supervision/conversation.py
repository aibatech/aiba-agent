"""Read-only workforce reporting bound to the runtime's authenticated owner."""
from supervision.store import WorkforceStore
from supervision.assignments import AssignmentStore
from supervision.runtime import Supervisor
from supervision.database import connect
from tools.base import ToolResult

def executive_brief(report):
    """Render trusted counts and owner-authored descriptions for the owner."""
    def label(value):
        return ' '.join(''.join(c if c.isprintable() else ' ' for c in value).split())
    lines=[]
    for objective in report['objectives']:
        text=f"{label(objective['description'])} — {objective['verified']} verified of {objective['assignments']} assignments."
        if objective['verified_assignment_target'] is not None:
            text+=f" Target: {objective['verified_assignment_target']} verified."
        lines.append(text)
    for item in report['attention']:
        lines.append(f"{label(item['description'])}: {item['action']}")
    if not lines:
        return 'No recorded objectives or assignments in this workspace.'
    return '\n'.join(lines)


class WorkforceReporting:
    def __init__(self, path, owner, approvals):
        self.path=path; self.owner=owner; self.approvals=approvals

    def report(self, workspace=None, view='summary'):
        owner=self.owner()
        if not isinstance(owner,str) or not owner.strip():
            return ToolResult(False,error='Authenticated owner context required')
        if workspace is not None and (not isinstance(workspace,str) or not 1<=len(workspace.strip())<=128):
            return ToolResult(False,error='Choose a valid workspace')
        if view not in {'summary','agents','assignments','recommendation'}:
            return ToolResult(False,error='Unsupported report view')
        workforce=WorkforceStore(self.path)
        assignments=AssignmentStore(workforce)
        if workspace is None:
            with connect(self.path) as db:
                spaces=[r[0] for r in db.execute('SELECT workspace FROM workforce_agents WHERE owner=? UNION SELECT workspace FROM workforce_objectives WHERE owner=? ORDER BY workspace',(owner,owner))]
            return ToolResult(True,{'workspaces':spaces,'next_step':'Choose a workspace to read its evidence. No external agent visibility is implied.'},verified=True)
        runtime=Supervisor(assignments,self.approvals)
        if view=='summary':
            output=runtime.report(owner,workspace)
            output['brief']=executive_brief(output)
        elif view=='agents': output=workforce.briefing(owner,workspace)
        elif view=='assignments': output={'assignments':assignments.list(owner,workspace)}
        else: output=runtime.recommend_agent(owner,workspace)
        return ToolResult(True,output,verified=True)

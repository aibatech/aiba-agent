"""Local operator inventory CLI. Remote agents must not receive shell access."""
import argparse
import json
from pathlib import Path
from supervision.store import WorkforceStore

def main():
    parser = argparse.ArgumentParser(description='AIBA Chief of Staff workforce inventory')
    parser.add_argument('--database', type=Path, required=True)
    parser.add_argument('--owner', required=True)
    parser.add_argument('--workspace', required=True)
    commands = parser.add_subparsers(dest='command', required=True)
    register = commands.add_parser('register')
    register.add_argument('--name', required=True)
    register.add_argument('--role', required=True)
    register.add_argument('--integration', required=True)
    register.add_argument('--capability', action='append', default=[])
    commands.add_parser('briefing')
    disable = commands.add_parser('disable'); disable.add_argument('agent_id')
    args = parser.parse_args()
    store = WorkforceStore(args.database)
    if args.command == 'register':
        result = {'agent_id': store.register(args.owner,args.workspace,args.name,args.role,args.integration,args.capability)}
    elif args.command == 'disable':
        store.set_enabled(args.owner,args.workspace,args.agent_id,False); result = {'disabled': args.agent_id}
    else:
        result = store.briefing(args.owner,args.workspace)
    print(json.dumps(result, indent=2))

if __name__ == '__main__': main()

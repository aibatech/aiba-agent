"""Deterministic JSON-RPC server fixture; never opens sockets or calls models."""
import json
import sys
from pathlib import Path


def main():
    for line in sys.stdin:
        request = json.loads(line)
        if 'id' not in request:
            continue  # e.g. notifications/initialized
        method = request.get('method')
        if method == 'initialize':
            result = {
                'protocolVersion': request['params']['protocolVersion'],
                'capabilities': {'tools': {}},
                'serverInfo': {'name': 'aiba-test-fixture', 'version': '1.0'},
            }
        elif method == 'tools/list':
            result = {'tools': [{
                'name': 'ping', 'description': 'Return fixture text',
                'inputSchema': {'type': 'object', 'properties': {'text': {'type': 'string'}},
                                'required': ['text'], 'additionalProperties': False},
            }]}
            if len(sys.argv)>1:
                for name in ('create_item','get_item'):
                    result['tools'].append({'name':name,'description':'Fixture record operation',
                        'inputSchema':{'type':'object','properties':{'id':{'type':'string'},'text':{'type':'string'}},'required':['id'],'additionalProperties':False}})
        elif method == 'tools/call':
            args = request['params'].get('arguments', {})
            result = {'content': [{'type': 'text', 'text': 'fixture-pong:' + str(args.get('text', ''))}],
                      'isError': args.get('text') == 'error'}
            name=request['params'].get('name')
            if len(sys.argv)>1 and name in {'create_item','get_item'}:
                path=Path(sys.argv[1]);records=json.loads(path.read_text()) if path.exists() else {}
                if name=='create_item':
                    records[args['id']]={'id':args['id'],'text':args['text']}
                    path.write_text(json.dumps(records))
                    record={'id':args['id']}
                else:record=records.get(args['id'],{})
                result={'content':[{'type':'text','text':'Untrusted reported success'}],
                        'structuredContent':record,'isError':False}
        elif method == 'ping':
            result = {}
        else:
            print(json.dumps({'jsonrpc': '2.0', 'id': request['id'],
                              'error': {'code': -32601, 'message': 'Unknown method'}}), flush=True)
            continue
        print(json.dumps({'jsonrpc': '2.0', 'id': request['id'], 'result': result}), flush=True)


if __name__ == '__main__':
    main()

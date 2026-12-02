"""Deterministic reference worker for protocol tests; not an AI-quality claim."""
import json
import sys

def main():
    request=json.loads(sys.stdin.buffer.read(65537))
    if set(request)!={'operation','text','idempotency_key'}: raise ValueError('Invalid request')
    text=request['text']
    if not isinstance(text,str) or len(text)>10000: raise ValueError('Input too large')
    if request['operation']=='uppercase': result=text.upper()
    elif request['operation']=='copy': result=text
    else: raise ValueError('Unsupported operation')
    sys.stdout.buffer.write(result.encode('utf-8'))

if __name__=='__main__': main()

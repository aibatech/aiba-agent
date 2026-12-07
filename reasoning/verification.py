"""Trusted postconditions. Models cannot provide or override verifier callbacks."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path

# Trusted built-in observations only. Unknown/extension tools are consequential
# until their actual effects have independent verification; model text cannot
# classify a tool as safe to replay.
READ_ONLY_TOOLS = frozenset({
    'workforce_report','list_files','read_file','host_list_files','host_read_file','host_search_files',
    'search_memory','list_memories','session_search','session_history',
    'web_search','web_extract','browser_state','browser_page_text','browser_status',
    'desktop_screen_size','desktop_clipboard_read','desktop_node_status',
    'list_skills','skill_instructions','secret_list_names',
})


def completion_evidence(name, result):
    return result.ok and (result.verified is True or
                         (name in READ_ONLY_TOOLS and result.verified is not False))


def json_record(value):
    """An exact bounded JSON record, never prose or an embedded success claim."""
    if isinstance(value,str):
        if len(value)>1024*1024:raise ValueError('Observation exceeds limit')
        def unique(pairs):
            record={}
            for key,item in pairs:
                if key in record:raise ValueError('Ambiguous observation')
                record[key]=item
            return record
        def invalid_constant(value):raise ValueError('Nonfinite observation')
        value=json.loads(value,object_pairs_hook=unique,parse_constant=invalid_constant)
    if not isinstance(value,dict):raise ValueError('Structured observation required')
    return value


def record_path(value, path):
    if not isinstance(path,list) or not 1<=len(path)<=8 or any(not isinstance(k,str) or not k or len(k)>100 for k in path):
        raise ValueError('Bounded object path required')
    for key in path:
        if not isinstance(value,dict) or key not in value:raise ValueError('Observation field unavailable')
        value=value[key]
    if value is None:raise ValueError('Missing evidence cannot match')
    return value


def same_record_value(left,right):
    # JSON booleans and numbers differ even though Python True == 1.
    return json.dumps(left,sort_keys=True,allow_nan=False,separators=(',',':'))==json.dumps(right,sort_keys=True,allow_nan=False,separators=(',',':'))


def verify_file_write(resolve, arguments, result):
    path = resolve(arguments['path'])
    expected = arguments['content'].encode('utf-8')
    digest = hashlib.sha256()
    size = 0
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            digest.update(chunk); size += len(chunk)
            if size > len(expected):
                return False
    return size == len(expected) and digest.digest() == hashlib.sha256(expected).digest()


def verify_file_delete(resolve, arguments, result):
    path = resolve(arguments['path'])
    return not path.exists() and not path.is_symlink()

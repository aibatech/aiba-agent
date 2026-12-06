from __future__ import annotations
import os,re
from pathlib import Path

KEY_RE=re.compile(r'^[A-Z][A-Z0-9_]*$')


def parse_env(text: str) -> dict[str,str]:
    """Bounded, literal dotenv assignments; no expansion or shell execution.

    Supports export, inline comments and single/double quotes. Multiline values
    use escaped newlines inside double quotes; physical multiline assignments,
    duplicate keys and malformed quotes fail before any environment mutation.
    """
    if len(text.encode('utf-8'))>1024*1024 or '\x00' in text:
        raise ValueError('Invalid or oversized environment input')
    loaded={}
    for number,line in enumerate(text.splitlines(),1):
        line=line.strip()
        if not line or line.startswith('#'):continue
        if line.startswith('export ') or line.startswith('export\t'):line=line[6:].lstrip()
        if '=' not in line:raise ValueError(f'Invalid .env line {number}')
        key,value=line.split('=',1);key=key.strip();value=value.strip()
        if not KEY_RE.fullmatch(key) or key in loaded:raise ValueError(f'Invalid or duplicate .env key on line {number}')
        if value.startswith(('"',"'")):
            quote=value[0];chars=[];index=1
            while index<len(value):
                char=value[index]
                if char==quote:break
                if quote=='"' and char=='\\' and index+1<len(value):
                    index+=1;char=value[index]
                    char={'n':'\n','r':'\r','t':'\t','\\':'\\','"':'"'}.get(char,'\\'+char)
                chars.append(char);index+=1
            if index==len(value) or (value[index+1:].strip() and not value[index+1:].lstrip().startswith('#')):
                raise ValueError(f'Malformed .env quoting on line {number}')
            value=''.join(chars)
        else:
            value=re.split(r'\s+#',value,maxsplit=1)[0].rstrip()
        loaded[key]=value
    return loaded


def load_env(path:Path,override:bool=False)->dict[str,str]:
    """Parse the whole file before updating the process environment."""
    if not path.is_file():return {}
    from security.private_file import read_private_text
    loaded=parse_env(read_private_text(path))
    for key,value in loaded.items():
        if override or key not in os.environ:os.environ[key]=value
    return loaded


def quote_env(value:str)->str:
    if '\x00' in value:raise ValueError('Environment values cannot contain NUL')
    return '"'+value.replace('\\','\\\\').replace('"','\\"').replace('\n','\\n').replace('\r','\\r').replace('\t','\\t')+'"'

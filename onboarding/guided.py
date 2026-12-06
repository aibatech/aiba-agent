"""Read-only setup discovery and explicitly requested Ollama downloads."""
import json
import os
import platform
import re
import shutil
import subprocess
import time
import urllib.request
from functools import lru_cache
from pathlib import Path

from models.provider import _DirectProviderRequest, _get


OLLAMA = 'http://127.0.0.1:11434'
# Ollama library download sizes in decimal GB. Working sets are conservative
# estimates for a modest 4K context, separate from OS headroom.
MODELS = [('qwen3:0.6b', 0.523, 2), ('qwen3:1.7b', 1.4, 3.5), ('qwen3:4b', 2.5, 5), ('qwen3:8b', 5.2, 9), ('qwen3:14b', 9.3, 15)]


def command(*args):
    try:
        return subprocess.run(args, capture_output=True, text=True, check=True, timeout=4).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ''


def hardware():
    system, arch = platform.system(), platform.machine()
    total = available = None
    if system == 'Darwin':
        raw = command('/usr/sbin/sysctl', '-n', 'hw.memsize')
        total = int(raw) if raw.isdigit() else None
        stats = command('/usr/bin/vm_stat')
        page = re.search(r'page size of (\d+)', stats)
        counts = re.findall(r'Pages (?:free|inactive):\s+(\d+)', stats)
        if page and counts:
            available = int(page[1]) * sum(map(int, counts))
    elif system == 'Linux':
        try:
            fields = dict(re.findall(r'^(MemTotal|MemAvailable):\s+(\d+)', Path('/proc/meminfo').read_text(), re.M))
            total, available = (int(fields[k])*1024 for k in ('MemTotal','MemAvailable'))
            limit = Path('/sys/fs/cgroup/memory.max')
            if limit.is_file() and (cap := limit.read_text().strip()).isdigit():
                total = min(total, int(cap))
                available = min(available, max(0, int(cap)-int(Path('/sys/fs/cgroup/memory.current').read_text())))
        except (OSError, KeyError, ValueError):
            pass
    elif system == 'Windows':
        raw = command('powershell.exe','-NoProfile','-NonInteractive','-Command',
                      'Get-CimInstance Win32_OperatingSystem | Select TotalVisibleMemorySize,FreePhysicalMemory | ConvertTo-Json -Compress')
        if raw:
            info = json.loads(raw)
            total, available = (int(info[k])*1024 for k in ('TotalVisibleMemorySize','FreePhysicalMemory'))
    unified = system == 'Darwin' and arch == 'arm64'
    gpu = 'Apple Silicon (unified memory)' if unified else None
    vram = None
    if shutil.which('nvidia-smi'):
        line = command('nvidia-smi','--query-gpu=name,memory.free','--format=csv,noheader,nounits').splitlines()
        if line and ',' in line[0]:
            gpu, amount = line[0].rsplit(',',1)
            vram = int(amount.strip())*1048576 if amount.strip().isdigit() else None
    root = Path(os.environ.get('OLLAMA_MODELS') or Path.home()).expanduser()
    while not root.exists() and root != root.parent:
        root=root.parent
    disk = shutil.disk_usage(root).free
    try:
        tags = _get(OLLAMA+'/api/tags',{},timeout=2)['models']
        running = True
    except (RuntimeError, KeyError, OSError):
        tags, running = [], False
    installed = [m['name'] for m in tags if isinstance(m.get('name'),str)]
    choices = [dict(id=name,gb=size,memory=need,downloaded=name in installed)
               for name,size,need in MODELS if available and available >= (need+2)*10**9
               and (name in installed or disk >= (size+2)*10**9)]
    return dict(os=system,arch=arch,total=total,available=available,disk=disk,gpu=gpu,vram=vram,
                unified=unified,running=running,installed=bool(shutil.which('ollama')) or running,
                models=installed,choices=choices)


def pull(name):
    req = urllib.request.Request(OLLAMA+'/api/pull',data=json.dumps({'model':name,'stream':True}).encode(),
                                 headers={'Content-Type':'application/json'})
    try:
        with urllib.request.build_opener(_DirectProviderRequest()).open(req,timeout=90) as response:
            for line in response:
                data=json.loads(line)
                if 'error' in data:
                    break
                yield json.dumps({k:data[k] for k in ('status','completed','total') if k in data})+'\n'
                if data.get('status')=='success':
                    return
    except (OSError, ValueError):
        pass
    yield '{"error":"Download interrupted. Check available space and reopen Ollama, then retry."}\n'


@lru_cache(maxsize=2)
def free_catalog(period):
    data=_get('https://openrouter.ai/api/v1/models',{},timeout=12)['data']
    choices=[]
    for model in data:
        price=model.get('pricing') or {}
        if (model['id'].endswith(':free') and 'tools' in (model.get('supported_parameters') or [])
                and all(price.get(k)=='0' for k in ('prompt','completion'))
                and float(price.get('request') or 0)==0):
            choices.append({'id':model['id'],'name':model.get('name') or model['id'],
                            'context':model.get('context_length') or 0,
                            'reasoning':'reasoning' in model['supported_parameters']})
    return sorted(choices,key=lambda m:(m['reasoning'],m['context']),reverse=True)


def free_models():
    return free_catalog(int(time.time()//21600))


@lru_cache(maxsize=2)
def free_terms(period):
    req=urllib.request.Request('https://openrouter.ai/pricing',headers={'Accept':'text/markdown','User-Agent':'AIBA-Agent-Onboarding/1.0'})
    with urllib.request.build_opener(_DirectProviderRequest()).open(req,timeout=8) as response:
        doc=response.read(200000).decode()
    allowance=re.search(r'^\| Rate limits \|\s*([\d,]+ requests/(?:day|minute))\s*\|',doc,re.M)
    card=re.search(r'^\| Payment options \| No \|',doc,re.M)
    minute=re.search(r'\b(\d+) requests per minute',doc)
    rate=allowance[1] if allowance else None
    if minute and rate:rate=minute[1]+' requests/minute and '+rate
    return {'allowance':rate,'no_card':bool(card),'source':'https://openrouter.ai/pricing',
            'verified_at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}


@lru_cache(maxsize=2)
def groq_free_models(period):
    req=urllib.request.Request('https://console.groq.com/docs/rate-limits',headers={'User-Agent':'AIBA-Agent-Onboarding/1.0'})
    with urllib.request.build_opener(_DirectProviderRequest()).open(req,timeout=8) as response:
        page=response.read(800000).decode()
    # Require the active free-plan tab. If the layout changes, withhold rates.
    active=re.search(r'<button[^>]*class="[^"]*bg-black[^"]*"[^>]*>Free Plan Limits</button>',page)
    if not active:
        return []
    table=page[active.end():].split('</tbody>',1)[0]
    choices=[]
    for row in re.findall(r'<tr\b[^>]*>(.*?)</tr>',table,re.S):
        cells=[' '.join(re.sub('<[^>]+>',' ',cell).split()) for cell in re.findall(r'<td\b[^>]*>(.*?)</td>',row,re.S)]
        if len(cells)<5 or cells[0] not in ('openai/gpt-oss-120b','openai/gpt-oss-20b'):
            continue
        if not all(re.fullmatch(r'[\d.,]+[KM]?',v) for v in cells[1:5]):
            continue
        choices.append({'id':cells[0],'name':cells[0],'reasoning':True,'context':131072,
                        'source':'https://console.groq.com/docs/rate-limits',
                        'verified_at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
                        'allowance':f'{cells[1]} requests/minute and {cells[2]} requests/day; {cells[3]} tokens/minute and {cells[4]} tokens/day'})
    return sorted(choices,key=lambda row:row['id']!='openai/gpt-oss-120b')

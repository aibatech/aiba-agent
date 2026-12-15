"""Local capacity and installed Ollama manifests. No inference or model downloads."""
import os
import sys
import subprocess
from importlib import import_module
import re
from pathlib import Path


def installed_models():
    directory = Path(os.environ.get('OLLAMA_MODELS') or Path.home()/'.ollama'/'models')
    root = directory/'manifests'/'registry.ollama.ai'
    names = []
    remaining = 512
    try:
        with os.scandir(root/'library') as models:
            for model in models:
                remaining -= 1
                if remaining <= 0:
                    break
                if not model.is_dir(follow_symlinks=False) or not re.fullmatch(r'[\w.-]{1,100}',model.name):
                    continue
                with os.scandir(model.path) as tags:
                    for tag in tags:
                        remaining -= 1
                        if remaining <= 0:
                            return sorted(names)
                        if tag.is_file(follow_symlinks=False) and re.fullmatch(r'[\w.-]{1,100}',tag.name):
                            names.append(f'{model.name}:{tag.name}')
    except FileNotFoundError:
        pass
    except OSError:
        return None
    return sorted(names)


def available_memory():
    try:
        return int(import_module('psutil').virtual_memory().available)
    except (ImportError, OSError, NotImplementedError):
        return None


def gpu_memory():
    """Greatest measured free dedicated memory on one NVIDIA adapter, if reported."""
    if os.name=='nt':
        path=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'nvidia-smi.exe'
    elif sys.platform.startswith('linux'):
        path=Path('/usr/bin/nvidia-smi')
    else:return None
    if not path.is_file():return None
    try:
        result=subprocess.run([str(path),'--query-gpu=memory.free','--format=csv,noheader,nounits'],
                              capture_output=True,text=True,timeout=1,check=True)
        values=[int(line)*1024**2 for line in result.stdout.splitlines() if line.strip().isdigit()]
        return max(values,default=None)
    except (OSError,subprocess.SubprocessError,ValueError):
        return None


def placement_resources(workspace):
    import shutil
    try:disk=shutil.disk_usage(workspace).free
    except OSError:disk=None
    return {'logical_cpus':os.cpu_count(),'available_memory_bytes':available_memory(),
            'disk_free_bytes':disk,'gpu_free_bytes':gpu_memory(),'installed_ollama_models':installed_models()}


def validate_requirements(requirements):
    if not isinstance(requirements,dict) or set(requirements)-{'min_cpus','min_memory_bytes','min_disk_bytes','min_gpu_bytes','model'}:
        raise ValueError('Unsupported device resource requirement')
    cpus=requirements.get('min_cpus',1)
    sizes=[requirements.get(key,0) for key in ('min_memory_bytes','min_disk_bytes','min_gpu_bytes')]
    model=requirements.get('model')
    if type(cpus) is not int or cpus<1 or any(type(size) is not int or size<0 for size in sizes):
        raise ValueError('Positive CPU count and nonnegative memory required')
    if model is not None and (not isinstance(model,str) or len(model)>220):
        raise ValueError('Bounded model identity required')


def fits(resources,requirements):
    cpu=resources.get('logical_cpus')
    if type(cpu) is not int or cpu<requirements.get('min_cpus',1):return False
    for requirement,measurement in (('min_memory_bytes','available_memory_bytes'),('min_disk_bytes','disk_free_bytes'),
                                    ('min_gpu_bytes','gpu_free_bytes')):
        value=resources.get(measurement)
        minimum=requirements.get(requirement,0)
        if minimum and (type(value) is not int or value<minimum):return False
    model=requirements.get('model')
    return not model or model in (resources.get('installed_ollama_models') or [])

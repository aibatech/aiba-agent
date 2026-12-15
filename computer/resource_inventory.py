"""Local capacity and installed Ollama manifests. No inference or model downloads."""
import os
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
        import psutil
        return int(psutil.virtual_memory().available)
    except (ImportError, OSError, NotImplementedError):
        return None


def validate_requirements(requirements):
    if not isinstance(requirements,dict) or set(requirements)-{'min_cpus','min_memory_bytes','model'}:
        raise ValueError('Unsupported device resource requirement')
    cpus=requirements.get('min_cpus',1)
    memory=requirements.get('min_memory_bytes',0)
    model=requirements.get('model')
    if type(cpus) is not int or cpus<1 or type(memory) is not int or memory<0:
        raise ValueError('Positive CPU count and nonnegative memory required')
    if model is not None and (not isinstance(model,str) or len(model)>220):
        raise ValueError('Bounded model identity required')


def fits(resources,requirements):
    cpu=resources.get('logical_cpus')
    memory=resources.get('available_memory_bytes')
    model=requirements.get('model')
    return (type(cpu) is int and cpu>=requirements.get('min_cpus',1)
            and (not requirements.get('min_memory_bytes') or type(memory) is int and memory>=requirements['min_memory_bytes'])
            and (not model or model in (resources.get('installed_ollama_models') or [])))

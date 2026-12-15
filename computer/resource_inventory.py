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
                            break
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

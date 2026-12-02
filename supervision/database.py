"""Make supervisory database access cooperate with profile maintenance."""
from contextlib import contextmanager
from pathlib import Path
from operations.maintenance import ProfileLease
from sqlite_utils import connect as sqlite_connect

@contextmanager
def connect(path, **kwargs):
    with ProfileLease(Path(path).parent,runtime=True):
        with sqlite_connect(path,**kwargs) as db:
            yield db

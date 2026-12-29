"""Publish one complete result in a trusted local directory without replacement."""
import os
from pathlib import Path
from tempfile import mkstemp


def save(path,data):
    target=Path(path)
    fd,temp=mkstemp(dir=target.parent,prefix=".kinet-",suffix=".partial")
    try:
        with os.fdopen(fd,"wb") as f:
            if f.write(data)!=len(data):
                raise OSError("short write")
            f.flush()
            os.fsync(f.fileno())
        if os.name=="nt":
            os.rename(temp,target)  # Windows refuses an existing destination.
            temp=None
        else:
            os.link(temp,target)    # Never fall back to overwrite or copy.
    finally:
        if temp is not None:
            Path(temp).unlink(missing_ok=True)

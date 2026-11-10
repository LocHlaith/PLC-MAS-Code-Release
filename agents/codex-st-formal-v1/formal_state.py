"""Coordinate result snapshots with task-directory cleanup in one controller."""
from functools import wraps
import threading


STATE_LOCK = threading.RLock()


def synchronized(function):
    @wraps(function)
    def guarded(*args, **kwargs):
        with STATE_LOCK:
            return function(*args, **kwargs)
    return guarded

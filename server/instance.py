"""Windows single-instance guard for the local Flask controller."""
import atexit
import os
import sys

class InstanceLock:
    def __init__(self, path):
        self.path = path
        self.handle = None

    def acquire(self):
        # msvcrt byte-range locks are released by Windows if this process dies.
        import msvcrt
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        self.handle = open(self.path, "a+", encoding="utf8")
        try:
            self.handle.seek(0)
            if not self.handle.read(1):
                self.handle.write("0")
                self.handle.flush()
            self.handle.seek(0)
            msvcrt.locking(self.handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            self.handle.close()
            self.handle = None
            return False
        atexit.register(self.release)
        return True

    def release(self):
        if not self.handle:
            return
        try:
            import msvcrt
            self.handle.seek(0)
            msvcrt.locking(self.handle.fileno(), msvcrt.LK_UNLCK, 1)
            self.handle.close()
        except OSError:
            pass
        self.handle = None

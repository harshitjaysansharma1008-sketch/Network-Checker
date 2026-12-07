"""Network Checker 3D - local-first network topology explorer."""
import os
import sys
from server.instance import InstanceLock
from server.api import create_app

ROOT = os.path.dirname(os.path.abspath(__file__))
LOCK = InstanceLock(os.path.join(ROOT, "data", "network-checker.lock"))

if not LOCK.acquire():
    print("Network Checker 3D is already running at http://127.0.0.1:5000")
    sys.exit(0)

app = create_app()

if __name__ == "__main__":
    # Explicitly disable Flask's reloader: this local desktop tool must have
    # one controller process, not a supervising/restarted child process.
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True, use_reloader=False)

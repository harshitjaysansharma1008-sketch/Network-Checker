"""Small Windows-only controller for the Network Checker listener."""
import sys
import psutil

PORT = 5000

def listener_pid():
    for connection in psutil.net_connections(kind="tcp"):
        if connection.status == psutil.CONN_LISTEN and connection.laddr and connection.laddr.port == PORT:
            return connection.pid
    return None

def main():
    command = sys.argv[1] if len(sys.argv) > 1 else "pid"
    pid = listener_pid()
    if command == "pid":
        print(pid or "")
        return 0
    if command == "stop":
        if not pid:
            print("No Network Checker server is listening on port 5000.")
            return 0
        process = psutil.Process(pid)
        process.terminate()
        try:
            process.wait(timeout=4)
        except psutil.TimeoutExpired:
            process.kill()
        print(f"Stopped Network Checker server PID {pid}.")
        return 0
    return 2

raise SystemExit(main())

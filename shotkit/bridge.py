"""Local listener inside Houdini. Accepts only this package's named commands, with a per-run token."""
import json
import os
import queue
import secrets
import socketserver
import sys
import threading
import time
import traceback

from .config import RUN, code_stamp

IDLE_SECONDS = 1800


def _serve(kind: str, dispatch):
    token = secrets.token_hex(24)

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            line = self.rfile.readline(4_000_000)
            if not line:  # just a "are you there" probe
                return
            try:
                request = json.loads(line)
                if not secrets.compare_digest(str(request.get("token")), token):
                    return
                reply = {"ok": True, "result": dispatch(request["command"], request.get("args", {}))}
            except Exception as error:
                if type(error).__name__ != "ShotError":
                    traceback.print_exc()
                reply = {"ok": False, "error": f"{error}" or type(error).__name__}
            self.wfile.write(json.dumps(reply).encode() + b"\n")

    class Server(socketserver.ThreadingTCPServer):
        daemon_threads = True

    server = Server(("127.0.0.1", 0), Handler)
    RUN.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = RUN / f"{kind}.json"
    path.write_text(json.dumps({"port": server.server_address[1], "token": token, "pid": os.getpid(), "stamp": code_stamp()}))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, path


def _call(commands, name, args):
    if name not in commands:
        raise ValueError(f"Unknown command '{name}'.")
    return commands[name](**args)


def start_in_interface():
    """Called from uiready.py: commands run on Houdini's main thread so the scene stays safe."""
    import atexit

    import hdefereval

    from .builder import COMMANDS
    _, path = _serve("interface", lambda name, args:
                     hdefereval.executeInMainThreadWithResult(_call, COMMANDS, name, args))
    atexit.register(lambda: path.unlink(missing_ok=True))


def run_headless(commands=None, idle=IDLE_SECONDS):
    """Runs under hython; quits when idle so the licence is freed."""
    if commands is None:
        from .builder import COMMANDS as commands
    jobs = queue.Queue()

    def dispatch(name, args):
        done = queue.Queue()
        jobs.put((name, args, done))
        ok, value = done.get()
        if not ok:
            raise value
        return value

    server, path = _serve("headless", dispatch)
    try:
        while True:
            try:
                name, args, done = jobs.get(timeout=idle)
            except queue.Empty:
                return
            if name == "quit":
                path.unlink(missing_ok=True)
                done.put((True, None))
                time.sleep(0.3)  # let the reply leave
                return
            try:
                done.put((True, _call(commands, name, args)))
            except Exception as error:
                done.put((False, error))
    finally:
        path.unlink(missing_ok=True)
        server.shutdown()


if __name__ == "__main__":
    print("Houdini Shots worker starting", file=sys.stderr, flush=True)
    run_headless()

"""Talks to Houdini: the open window if there is one, otherwise a hidden Houdini it starts."""
import json
import os
import socket
import subprocess
import threading
import time

from .config import ROOT, RUN, code_stamp, tool

NO_LICENCE = ("Houdini has no licence on this computer. Open Houdini's License Administrator, sign in and install a "
              "licence (the free Apprentice one works), then try again.")
_starting = threading.Lock()


class HoudiniError(RuntimeError):
    pass


def _connect(kind: str):
    try:
        info = json.loads((RUN / f"{kind}.json").read_text())
        return socket.create_connection(("127.0.0.1", info["port"]), timeout=2), info["token"]
    except (OSError, ValueError, KeyError):
        return None


def connected() -> str | None:
    for kind in ("interface", "headless"):
        link = _connect(kind)
        if link:
            link[0].close()
            return kind
    return None


def _start_headless(wait=100):
    RUN.mkdir(mode=0o700, parents=True, exist_ok=True)
    log = RUN / "headless.log"
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    env.pop("VIRTUAL_ENV", None)
    with open(log, "w", encoding="utf-8") as out:
        process = subprocess.Popen([str(tool("hython")), "-m", "shotkit.bridge"], cwd=ROOT, env=env,
                                   stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    deadline = time.time() + wait
    while time.time() < deadline:
        if _connect_check():
            return
        if process.poll() is not None:
            text = log.read_text(encoding="utf-8", errors="replace").strip()
            raise HoudiniError(NO_LICENCE if "No licenses" in text else f"Houdini could not start: {text[-1500:]}")
        time.sleep(0.4)
    process.kill()
    raise HoudiniError(f"Houdini did not start within {wait} seconds. See {log}.")


def _connect_check():
    link = _connect("headless")
    if link:
        link[0].close()
    return bool(link)


def _retire_old_code():
    """A hidden Houdini keeps old code in memory after an update, so ask it to leave."""
    try:
        if json.loads((RUN / "headless.json").read_text())["stamp"] == code_stamp():
            return
    except (OSError, ValueError, KeyError):
        return
    link = _connect("headless")
    if link:
        with link[0] as connection:
            connection.settimeout(60)
            connection.sendall(json.dumps({"token": link[1], "command": "quit"}).encode() + b"\n")
            connection.makefile("rb").readline()


def call(command: str, timeout: float = 600, **args):
    with _starting:
        _retire_old_code()
        link = _connect("interface") or _connect("headless")
        if link is None:
            _start_headless()
            link = _connect("headless")
    if link is None:
        raise HoudiniError("Lost the connection to Houdini. Try again.")
    connection, token = link
    with connection:
        connection.settimeout(timeout)
        connection.sendall(json.dumps({"token": token, "command": command, "args": args}).encode() + b"\n")
        try:
            line = connection.makefile("rb").readline()
        except TimeoutError:
            raise HoudiniError(f"Houdini did not finish '{command}' within {timeout:.0f} seconds.") from None
        except ConnectionError:
            line = b""
    if not line:
        raise HoudiniError("Houdini closed the connection, it may have crashed or been closed.")
    reply = json.loads(line)
    if not reply["ok"]:
        raise HoudiniError(reply["error"])
    return reply["result"]

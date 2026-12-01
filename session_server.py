import asyncio
import logging
import os
import shlex
import signal
import socket
from pathlib import Path
from typing import Optional

from aiohttp import WSMsgType, web

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("session_server")

PORT = int(os.environ.get("PORT", "8080"))
NOVNC_DIR = Path(os.environ.get("NOVNC_DIR", "/usr/share/novnc"))
MAX_SESSIONS = int(os.environ.get("MAX_SESSIONS", "2"))
GAME_JAVA_OPTS = shlex.split(os.environ.get("GAME_JAVA_OPTS", "-Xms256m -Xmx1536m"))
SCREEN_RESOLUTION = os.environ.get("SCREEN_RESOLUTION", "1600x900x24")
WS_HEARTBEAT = float(os.environ.get("WS_HEARTBEAT", "10.0"))


def _is_display_free(display: int) -> bool:
    return (
        not Path(f"/tmp/.X{display}-lock").exists()
        and not Path(f"/tmp/.X11-unix/X{display}").exists()
    )


def _find_free_port(excluded: set[int]) -> int:
    for _ in range(50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        if port not in excluded:
            return port
    raise RuntimeError("Could not allocate a free TCP port")


async def _terminate_proc(proc: Optional[asyncio.subprocess.Process], name: str) -> None:
    if proc is None or proc.returncode is not None:
        return
    try:
        proc.terminate()
    except ProcessLookupError:
        return
    try:
        await asyncio.wait_for(proc.wait(), timeout=2.0)
    except asyncio.TimeoutError:
        log.warning("Force-killing %s (pid=%s)", name, proc.pid)
        try:
            proc.kill()
        except ProcessLookupError:
            return
        await proc.wait()


class GameSession:
    def __init__(self, session_id: int, display: int, vnc_port: int) -> None:
        self.session_id = session_id
        self.display = display
        self.vnc_port = vnc_port
        self.xvfb_proc: Optional[asyncio.subprocess.Process] = None
        self.x11vnc_proc: Optional[asyncio.subprocess.Process] = None
        self.java_proc: Optional[asyncio.subprocess.Process] = None
        self._stopped = False

    async def start(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        display_str = f":{self.display}"
        x_socket = Path(f"/tmp/.X11-unix/X{self.display}")

        log.info("Session %d: starting Xvfb on %s", self.session_id, display_str)
        self.xvfb_proc = await asyncio.create_subprocess_exec(
            "Xvfb",
            display_str,
            "-screen",
            "0",
            SCREEN_RESOLUTION,
            "-nolisten",
            "tcp",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )

        for _ in range(100):
            if self.xvfb_proc.returncode is not None:
                raise RuntimeError(f"Xvfb exited early with code {self.xvfb_proc.returncode}")
            if x_socket.exists():
                break
            await asyncio.sleep(0.05)
        else:
            raise TimeoutError(f"Timed out waiting for Xvfb socket {x_socket}")

        log.info(
            "Session %d: starting x11vnc on %s -> 127.0.0.1:%d",
            self.session_id,
            display_str,
            self.vnc_port,
        )
        self.x11vnc_proc = await asyncio.create_subprocess_exec(
            "x11vnc",
            "-display",
            display_str,
            "-nopw",
            "-listen",
            "localhost",
            "-rfbport",
            str(self.vnc_port),
            "-xkb",
            "-noxdamage",
            "-wait",
            "20",
            "-defer",
            "20",
            "-once",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )

        env = os.environ.copy()
        env["DISPLAY"] = display_str
        log.info("Session %d: starting java RPG on %s", self.session_id, display_str)
        self.java_proc = await asyncio.create_subprocess_exec(
            "java",
            *GAME_JAVA_OPTS,
            "-cp",
            "/app/out",
            "RPG",
            env=env,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )

        for _ in range(200):
            if self.x11vnc_proc.returncode is not None:
                raise RuntimeError(f"x11vnc exited early with code {self.x11vnc_proc.returncode}")
            if self.java_proc.returncode is not None:
                raise RuntimeError(f"RPG exited early with code {self.java_proc.returncode}")
            try:
                reader, writer = await asyncio.open_connection("127.0.0.1", self.vnc_port)
                return reader, writer
            except OSError:
                await asyncio.sleep(0.05)

        raise TimeoutError(f"Timed out waiting for x11vnc on port {self.vnc_port}")

    async def stop(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        log.info("Session %d: tearing down (display=:%d)", self.session_id, self.display)
        await _terminate_proc(self.java_proc, "java RPG")
        await _terminate_proc(self.x11vnc_proc, "x11vnc")
        await _terminate_proc(self.xvfb_proc, "Xvfb")
        for path in (
            Path(f"/tmp/.X{self.display}-lock"),
            Path(f"/tmp/.X11-unix/X{self.display}"),
        ):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass


class SessionManager:
    def __init__(self, max_sessions: int) -> None:
        self.max_sessions = max_sessions
        self._lock = asyncio.Lock()
        self._next_id = 1
        self._used_displays: set[int] = set()
        self._used_ports: set[int] = set()
        self._sessions: dict[int, GameSession] = {}

    async def reserve(self) -> Optional[GameSession]:
        async with self._lock:
            if len(self._sessions) >= self.max_sessions:
                return None

            display = 100
            while display in self._used_displays or not _is_display_free(display):
                display += 1

            port = _find_free_port(self._used_ports)
            session_id = self._next_id
            self._next_id += 1

            self._used_displays.add(display)
            self._used_ports.add(port)
            session = GameSession(session_id, display, port)
            self._sessions[session_id] = session
            return session

    async def release(self, session: GameSession) -> None:
        await session.stop()
        async with self._lock:
            self._sessions.pop(session.session_id, None)
            self._used_displays.discard(session.display)
            self._used_ports.discard(session.vnc_port)

    async def shutdown_all(self) -> None:
        async with self._lock:
            sessions = list(self._sessions.values())
        await asyncio.gather(*(self.release(s) for s in sessions), return_exceptions=True)


async def handle_index(_request: web.Request) -> web.FileResponse:
    return web.FileResponse(NOVNC_DIR / "index.html")


async def handle_websockify(request: web.Request) -> web.StreamResponse:
    manager: SessionManager = request.app["session_manager"]
    session = await manager.reserve()
    if session is None:
        log.warning("Rejected connection: max sessions (%d) reached", manager.max_sessions)
        return web.Response(status=503, text="Server at capacity. Please try again shortly.")

    writer: Optional[asyncio.StreamWriter] = None
    ws: Optional[web.WebSocketResponse] = None
    try:
        reader, writer = await session.start()

        ws = web.WebSocketResponse(protocols=("binary",), heartbeat=WS_HEARTBEAT)
        await ws.prepare(request)
        log.info("Session %d: WebSocket connected", session.session_id)

        async def ws_to_tcp() -> None:
            assert ws is not None and writer is not None
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    writer.write(msg.data)
                    await writer.drain()
                elif msg.type == WSMsgType.TEXT:
                    writer.write(msg.data.encode("utf-8"))
                    await writer.drain()
                elif msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSING, WSMsgType.CLOSED, WSMsgType.ERROR):
                    break

        async def tcp_to_ws() -> None:
            assert ws is not None
            while True:
                data = await reader.read(65536)
                if not data:
                    break
                await ws.send_bytes(data)

        async def wait_java() -> None:
            if session.java_proc is not None:
                await session.java_proc.wait()
                log.info("Session %d: RPG exited with code %s", session.session_id, session.java_proc.returncode)

        tasks = [
            asyncio.create_task(ws_to_tcp()),
            asyncio.create_task(tcp_to_ws()),
            asyncio.create_task(wait_java()),
        ]
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            exc = task.exception()
            if exc and not isinstance(exc, (ConnectionResetError, BrokenPipeError, asyncio.CancelledError)):
                log.debug("Session %d bridge ended with: %r", session.session_id, exc)
    except Exception:
        log.exception("Session %d error", session.session_id)
        if ws is None:
            return web.Response(status=500, text="Failed to start game session")
    finally:
        if writer is not None:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass
        if ws is not None and not ws.closed:
            await ws.close()
        await manager.release(session)

    return ws


def create_app() -> web.Application:
    app = web.Application()
    manager = SessionManager(MAX_SESSIONS)
    app["session_manager"] = manager

    async def on_shutdown(_app: web.Application) -> None:
        log.info("Shutting down all active sessions...")
        await manager.shutdown_all()

    app.on_shutdown.append(on_shutdown)
    app.router.add_get("/", handle_index)
    app.router.add_get("/websockify", handle_websockify)
    app.router.add_static("/", NOVNC_DIR, show_index=False)
    return app


if __name__ == "__main__":
    log.info(
        "Starting session server on 0.0.0.0:%d (MAX_SESSIONS=%d, GAME_JAVA_OPTS=%s)",
        PORT,
        MAX_SESSIONS,
        " ".join(GAME_JAVA_OPTS),
    )
    web.run_app(create_app(), host="0.0.0.0", port=PORT, handle_signals=True)

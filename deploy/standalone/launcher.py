"""Start the packaged UI, API and in-process worker on one loopback socket."""

import argparse
from importlib.util import find_spec
import os
from pathlib import Path
import socket
import sys
import threading
import webbrowser


ROOT = Path(__file__).resolve().parent
HOST = "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("端口应为 1 到 65535 之间的整数。")
    if sys.version_info[:2] != (3, 11) or Path(sys.prefix).name.lower() != "torch311":
        sys.exit("请使用 Python 3.11 的 torch311 环境运行。请参阅使用说明.md。")
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))  # -I ignores PYTHONPATH and the current directory.
    required = ("uvicorn", "fastapi", "pydantic", "multipart", "httpx", "torch", "numpy", "scipy",
                "numba", "matplotlib", "rasterio", "pyproj", "shapely", "PIL", "clarabel", "cma",
                "ezdxf", "shapefile", "requests", "transformers", "mercantile")
    missing = [name for name in required if find_spec(name) is None]
    if missing:
        sys.exit(f"缺少依赖 {', '.join(missing)}。请运行 conda env update -n torch311 -f environment.yml")
    if not (ROOT / "web/index.html").is_file() or not (ROOT / "VERSION").is_file():
        sys.exit("运行包不完整，请将 ZIP 完整解压到可写目录。")
    try:
        sock = socket.create_server((HOST, args.port))
    except OSError as error:
        sys.exit(f"无法监听 {HOST}:{args.port}，请检查端口占用或用 --port 指定其他端口。{error}")
    with sock:
        os.environ.update(POWERGRID_STANDALONE="1", FRONTEND_URL="/index.html",
                          SOURCE_REVISION=(ROOT / "VERSION").read_text(encoding="ascii").strip(),
                          DATABASE_URL="sqlite://:memory:", REDIS_URL="")
        for directory in ("scenes", "outputs", "memory"):
            (ROOT / directory).mkdir(exist_ok=True)
        from backend.app.main import app
        from fastapi.staticfiles import StaticFiles
        from fastapi.responses import Response
        import uvicorn

        @app.get("/favicon.ico", include_in_schema=False)
        def favicon():
            return Response(status_code=204)

        app.mount("/", StaticFiles(directory=ROOT / "web"), name="web")
        url = f"http://{HOST}:{args.port}/"

        class LocalServer(uvicorn.Server):
            async def startup(self, sockets=None):
                await super().startup(sockets=sockets)
                if self.started:
                    print(f"电力选址与选线软件已启动，访问 {url} ，按 Ctrl+C 停止。", flush=True)
                    if not args.no_browser and (os.name == "nt" or os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")):
                        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()

        server = LocalServer(uvicorn.Config(app, host=HOST, port=args.port, proxy_headers=False))
        try:
            server.run(sockets=[sock])
        except KeyboardInterrupt:
            # Uvicorn replays Ctrl+C after the worker has finished shutting down.
            if not server.started:
                raise
        if not server.started:
            sys.exit("启动失败，请检查上述日志。")


if __name__ == "__main__":
    main()

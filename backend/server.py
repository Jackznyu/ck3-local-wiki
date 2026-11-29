"""Lightweight zero-dependency Python helper API for triggering local CK3 data rebuilds & auto-checking updates."""

from __future__ import annotations

import json
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from build_wiki import build_wiki, read_game_version

CONFIG_PATH = Path(__file__).resolve().parent / "config.json"
REBUILD_LOCK = threading.Lock()


def _get_paths():
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    base_dir = CONFIG_PATH.parent
    game_dir = Path(cfg["ck3_game_dir"])
    launcher_path = Path(cfg.get("ck3_launcher_settings", game_dir.parent / "launcher" / "launcher-settings.json"))
    output_dir = (base_dir / cfg.get("output_dir", "../frontend/public/data")).resolve()
    logs_dir = (base_dir / cfg.get("logs_dir", "../logs")).resolve()
    return game_dir, launcher_path, output_dir, logs_dir


def _append_startup_log(logs_dir: Path, message: str) -> None:
    logs_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(logs_dir / "startup.log", "a", encoding="utf-8") as f:
        f.write(f"[{ts}] {message}\n")


def _startup_version_check() -> None:
    """On Wiki launch, compare installed CK3 version vs built meta.json; auto-sync & log Diff if updated."""
    try:
        _, launcher_path, output_dir, logs_dir = _get_paths()
        installed_ver, _ = read_game_version(launcher_path)
        meta_path = output_dir / "meta.json"
        built_ver = None
        if meta_path.exists():
            try:
                built_ver = json.loads(meta_path.read_text(encoding="utf-8")).get("game_version")
            except Exception:
                built_ver = None

        if installed_ver == "Unknown":
            _append_startup_log(logs_dir, "Startup check skipped: unable to read CK3 launcher-settings.json")
            return

        if built_ver == installed_ver and (logs_dir / "latest_update_report.md").exists():
            _append_startup_log(logs_dir, f"Version unchanged ({installed_ver}); no rebuild needed.")
            return

        _append_startup_log(
            logs_dir,
            f"Detected game update or missing baseline (built={built_ver} -> installed={installed_ver}); starting auto-sync...",
        )
        if REBUILD_LOCK.acquire(blocking=False):
            try:
                meta = build_wiki(CONFIG_PATH, trigger_source="startup_auto_sync")
                sent = meta.get("sentinel", {})
                _append_startup_log(
                    logs_dir,
                    f"Auto-sync finished for {installed_ver} in {meta.get('build_seconds')}s "
                    f"(economy_changes={sent.get('economy_changes', 0)}, stacking_changes={sent.get('stacking_changes', 0)}). "
                    f"Report: {sent.get('latest_report')}",
                )
            except Exception as exc:
                _append_startup_log(logs_dir, f"Auto-sync FAILED: {exc}")
            finally:
                REBUILD_LOCK.release()
    except Exception as exc:
        print(f"[CK3 Wiki API] Startup version check error: {exc}")


class WikiApiHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self._send_json(200, {"ok": True})

    def do_GET(self) -> None:
        if self.path == "/api/health":
            self._send_json(200, {"ok": True, "config": str(CONFIG_PATH)})
            return
        if self.path == "/api/latest-log":
            _, _, _, logs_dir = _get_paths()
            rp = logs_dir / "latest_update_report.md"
            if rp.exists():
                self._send_json(200, {"ok": True, "path": str(rp), "content": rp.read_text(encoding="utf-8")})
            else:
                self._send_json(404, {"ok": False, "error": "尚无同步日志"})
            return
        self._send_json(404, {"ok": False, "error": "Not found"})

    def do_POST(self) -> None:
        if self.path == "/api/rebuild":
            if not REBUILD_LOCK.acquire(blocking=False):
                self._send_json(409, {"ok": False, "error": "正在重建中，请稍候..."})
                return
            try:
                meta = build_wiki(CONFIG_PATH, trigger_source="wiki_ui_button")
                self._send_json(200, {"ok": True, "meta": meta})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})
            finally:
                REBUILD_LOCK.release()
            return
        self._send_json(404, {"ok": False, "error": "Not found"})


def main() -> None:
    host, port = "127.0.0.1", 8765
    server = HTTPServer((host, port), WikiApiHandler)
    print(f"[CK3 Wiki API] Listening on http://{host}:{port} (POST /api/rebuild to re-sync CK3 files)")
    threading.Thread(target=_startup_version_check, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[CK3 Wiki API] Stopped.")


if __name__ == "__main__":
    main()

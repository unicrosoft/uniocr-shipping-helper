"""Isolated P0 desktop observation; GUI input is supplied by the tester.

Run with a new verification directory. Only generated fixtures are intended as
inputs. This does not replace app code, OCR, clipboard handling, or file drops.
Create STOP in that directory for orderly shutdown. A 15 minute safety timer
also shuts down the test instance; production instances/settings are untouched.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import uuid

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT / "src/uni_ocr"))


def write_json(path, data):
    temporary = path.with_suffix(".writing")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for attempt in range(10):
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(.005)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--reopen", action="store_true")
    args = parser.parse_args()
    root = args.destination.resolve()
    if not root.is_relative_to(PROJECT / "verification"):
        parser.error("Use a new directory inside this project's verification folder.")

    from app import MainWindow, run_application
    from core import install_offline_guard
    from hotkey_settings import HotkeySettings
    from startup_verification import isolated_startup
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    install_offline_guard()
    if args.reopen:
        config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    else:
        root.mkdir(parents=True, exist_ok=False)
        config = {"namespace": "verify-" + uuid.uuid4().hex}
        write_json(root / "config.json", config)
        from PIL import Image, ImageDraw, ImageFont
        fixtures = root / "fixtures"
        fixtures.mkdir()
        font = ImageFont.truetype("C:/Windows/Fonts/malgun.ttf", 48)
        images = []
        for lines in [("한국어 영어 문서 복사", "Hello world 123"),
                      ("두 번째 페이지", "Second page offline")]:
            image = Image.new("RGB", (1400, 650), "white")
            draw = ImageDraw.Draw(image)
            for index, line in enumerate(lines):
                draw.text((90, 90 + 120 * index), line, font=font, fill="black")
            images.append(image)
        images[0].save(fixtures / "A-synthetic.pdf", save_all=True, append_images=images[1:], resolution=144)
        images[0].save(fixtures / "B-synthetic.png")
        (fixtures / "C-broken.pdf").write_bytes(b"controlled invalid PDF")
        write_json(root / "fixture-hashes-before.json", {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in fixtures.iterdir()
        })
    application = QApplication([])
    application.setApplicationName("UniOCR P0 synthetic verification")
    states = []
    runtime = {"timer": None, "window": None, "activations": 0}

    def observe(window, guard):
        runtime["window"] = window
        window.setWindowTitle("유니 OCR · P0 합성 검증")
        window.setGeometry(0, 80, 1120, 820)
        original_reopen = window.reopen_window

        def reopened():
            runtime["activations"] += 1
            original_reopen()

        window.reopen_window = reopened

        def snapshot():
            view = window.view
            return {
                "pid": os.getpid(), "visible": window.isVisible(), "busy": window.busy,
                "path": window.path, "page": window.current_page, "page_count": window.page_count,
                "rotation": window.rotation, "words": [word.text for word in view.words],
                "selected": sorted(view.selected), "selection": view.selected_text(),
                "clipboard_matches_selection": bool(view.selected) and application.clipboard().text() == view.selected_text(),
                "zoom": view.transform().m11(),
                "scroll": [view.horizontalScrollBar().value(), view.verticalScrollBar().value()],
                "files": window.documents.paths(), "status": window.status.text(),
                "hotkey_registered": window.capture_hotkey.registered,
                "capture_pending": window.capture_session is not None,
                "tray_available": window.tray.available, "activations": runtime["activations"],
            }

        def tick():
            if (root / "STOP").exists():
                window.request_exit()
            state = snapshot()
            if not states or states[-1]["state"] != state:
                states.append({"elapsed": round(time.monotonic() - started, 3), "state": state})
                write_json(root / "state.json", state)
                write_json(root / "history.json", states)

        timer = QTimer(window)
        runtime["timer"] = timer
        timer.timeout.connect(tick)
        timer.start(200)
        QTimer.singleShot(900000, window.request_exit)

    started = time.monotonic()
    result = run_application(application, namespace=config["namespace"],
        window_factory=lambda: MainWindow(HotkeySettings(root / "settings.ini"),
                                         enable_tray=True, startup_manager=isolated_startup()),
        observer=observe, show_errors=False)
    suffix = "reopen" if args.reopen else "owner"
    write_json(root / ("result-" + suffix + ".json"), {
        "exit_code": result, "constructed": runtime["window"] is not None,
        "thread_stopped": runtime["window"] is None or not runtime["window"].thread.isRunning(),
    })
    return result


if __name__ == "__main__":
    raise SystemExit(main())

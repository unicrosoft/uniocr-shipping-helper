"""Validate recorded P0 desktop checkpoints, not just a rendered screenshot."""
import argparse
import hashlib
import json
from pathlib import Path


def validate(root):
    def read(name):
        return json.loads((root / name).read_text(encoding="utf-8"))

    checks = []
    result = {"passed": False, "checks": checks}

    def check(condition, name):
        if not condition:
            raise AssertionError(name)
        checks.append(name)

    fields = ("path", "page", "page_count", "rotation", "words", "selected",
              "selection", "zoom", "scroll")

    def frame(state):
        return {key: state[key] for key in fields}

    try:
        a0, a1, b = (read(name) for name in ("a0-before.json", "a1-before.json", "b-opened.json"))
        restored0, restored1 = (read(name) for name in ("a0-restored.json", "a1-restored.json"))
        broken, retry = read("after-broken.json"), read("b-after-retry.json")
        before_tray, tray, reopened = (read(name) for name in ("before-tray.json", "in-tray.json", "after-reopen.json"))
        history = [entry["state"] for entry in read("history.json")]
        hashes = read("fixture-hashes-before.json")
        check(hashes == {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                         for path in (root / "fixtures").iterdir()}, "generated input bytes unchanged")
        expected = {"한국어", "영어", "문서", "복사", "Hello", "world", "123"}
        check(expected.issubset(a0["words"]) and a0["page_count"] == 2, "PDF Korean English OCR and page count")
        check(expected.issubset(b["words"]) and b["page_count"] == 1, "PNG Korean English OCR")
        check(any(s["selection"] == "Hello" and s["clipboard_matches_selection"] for s in history),
              "native double click copies original Hello")
        check(any(s["selection"] == "Hello world 123" and s["clipboard_matches_selection"] for s in history),
              "native drag selection and Ctrl+C copy original sentence")
        check(len(a0["selected"]) == 3 and any(a0["scroll"]) and a0["zoom"] != 1,
              "first page has multiword selection zoom and nonzero scroll")
        check(a1["page"] == 1 and a1["rotation"] == 1, "second PDF page rotated independently")
        check(frame(a1) == frame(restored1), "file round trip restores rotated second page")
        check(frame(a0) == frame(restored0), "page round trip restores first page OCR selection zoom scroll rotation")
        check(frame(a0) == frame(broken), "broken PDF retains existing document and view")
        check("열지 못했습니다" in broken["status"] and not broken["busy"], "failed open explains failure and releases busy state")
        check(frame(b) == frame(retry), "normal PNG can be chosen after failed open")
        check(not tray["visible"] and tray["hotkey_registered"] and tray["tray_available"],
              "closing window retains tray and registered hotkey")
        check(frame(tray) == frame(before_tray), "closing to tray preserves work")
        check(reopened["visible"] and reopened["pid"] == tray["pid"] and reopened["activations"] == 1,
              "duplicate test launch reopens same process")
        check(frame(reopened) == frame(tray), "duplicate reopen preserves work")
        secondary = read("result-reopen.json")
        check(secondary["exit_code"] == 0 and not secondary["constructed"], "secondary exits without constructing another window")
        owner = read("result-owner.json")
        check(owner["exit_code"] == 0 and owner["thread_stopped"], "test owner exits with worker stopped")
        result["passed"] = True
    except (AssertionError, OSError, ValueError, KeyError, TypeError) as exc:
        result["error"] = str(exc)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    result = validate(args.destination.resolve())
    (args.destination / "desktop-summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

import queue
import threading

import streamlit as st

from engine.scan_controller import run_scan
from models.schemas import ScanConfig


def run_with_progress(cfg: ScanConfig):
    """Runs the scan in a worker thread (Playwright needs a clean thread) and streams progress to the UI."""
    q: queue.Queue = queue.Queue()
    out: dict = {}

    def worker():
        try:
            out["report"] = run_scan(cfg, progress=lambda s, p, m: q.put((s, p, m)))
        except Exception as e:  # surfaced to the UI
            out["error"] = str(e)
        finally:
            q.put(None)

    threading.Thread(target=worker, daemon=True).start()
    bar = st.progress(0, text="Starting...")
    log = st.empty()
    lines = []
    while True:
        item = q.get()
        if item is None:
            break
        stage, pct, msg = item
        bar.progress(min(pct, 100) / 100, text=msg or stage)
        lines.append(f"✅ {msg}" if pct >= 100 else f"⏳ {msg}")
        log.markdown("\n\n".join(lines[-6:]))
    bar.empty()
    log.empty()
    return out.get("report"), out.get("error")

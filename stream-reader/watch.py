"""Read a trading-bot stream (YouTube link, video file or a folder of screenshots) into spreadsheets.

Stand-alone tool (not part of any trading bot). Easiest: put links in links.txt and double-click
"Start Stream Reader.command". Or in Terminal from this folder:
    .venv/bin/python watch.py "https://www.youtube.com/watch?v=..."      # one video
    .venv/bin/python watch.py links.txt                                 # one link per line
    .venv/bin/python watch.py ~/Desktop/screenshots                     # a folder of screenshots

Output (in Downloads/Stream Reader Results): <name>-events.csv (every change it saw) and <name>-trades.csv (one row per
win or loss, with entry price, shares, side, price to beat and clock time). Send the trades files to
Claude for checking against Polymarket's official results and for decoding the pattern.

Personal research only: respect YouTube's terms; nothing is re-shared.
"""
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reader import Reader, Tracker  # noqa: E402

EVENT_FIELDS = ["video_seconds", "balance", "wins", "losses", "win_pct", "session_pl", "decision", "timer",
                "price_to_beat", "clock", "side", "shares", "entry", "now", "trade_pl", "current_ws", "longest_ws",
                "wl_corrected_from"]
TRADE_FIELDS = ["video_seconds", "result", "wins", "losses", "balance_before", "balance_after", "pnl", "side",
                "entry", "shares", "price_to_beat", "clock", "entry_timer", "first_decision"]


def out_dir():
    """Results go to Downloads/Stream Reader Results (separate from any trading bot)."""
    root = Path(os.getenv("STREAM_READER_OUT", Path.home() / "Downloads" / "Stream Reader Results"))
    root.mkdir(parents=True, exist_ok=True)
    return root


def ffmpeg():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        return "ffmpeg"


def source_info(link):
    """Video stream address and details for a YouTube (or other) link, via yt-dlp."""
    import yt_dlp
    with yt_dlp.YoutubeDL(dict(quiet=True, no_warnings=True,
                               format="bestvideo[height<=1080][ext=mp4]/bestvideo[height<=1080]/best")) as y:
        info = y.extract_info(link, download=False)
    return dict(url=info["url"], title=info.get("title", "video"), id=info.get("id", "video"),
                start=info.get("release_timestamp") or info.get("timestamp"), live=bool(info.get("is_live")),
                duration=info.get("duration"), headers=info.get("http_headers") or {})


def _ffmpeg_cmd(media, every, folder, start=0, length=None, headers=None, first=1):
    cmd = [ffmpeg(), "-nostdin", "-loglevel", "error"]
    if headers:
        cmd += ["-headers", "".join(f"{k}: {v}\r\n" for k, v in headers.items())]
    if str(media).startswith("http"):
        cmd += ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "30"]
    if start:
        cmd += ["-ss", str(start)]
    cmd += ["-i", str(media)]
    if length:
        cmd += ["-t", str(length)]
    return cmd + ["-vf", f"fps=1/{every}", "-q:v", "3", "-start_number", str(first), str(Path(folder) / "f%07d.jpg")]


def frames(media, every, folder, start=0, length=None, headers=None, refresh=None, max_waiting=60):
    """Yield (seconds, image) every `every` seconds from a video address or file, using ffmpeg.
    ffmpeg is paused while `max_waiting` pictures are unread (keeps the disk small). If the stream
    breaks (YouTube addresses expire after some hours), `refresh()` gets a new address and it carries on
    from the last picture read, up to 5 times."""
    import signal
    pos, tries = start, 0
    while True:
        first = int(round(pos / every)) + 1
        proc = subprocess.Popen(_ffmpeg_cmd(media, every, folder, pos, length and max(0, length - (pos - start)),
                                            headers, first))
        paused, got = False, 0
        try:
            while True:
                files = sorted(Path(folder).glob("f*.jpg"))
                running = proc.poll() is None
                if running and not paused and len(files) > max_waiting:
                    proc.send_signal(signal.SIGSTOP); paused = True
                elif paused and len(files) < max_waiting // 2:
                    proc.send_signal(signal.SIGCONT); paused = False
                ready = files[:-1] if running and not paused else files   # the newest file may still be writing
                if paused:
                    ready = files[:-1]
                for f in ready:
                    try:
                        img = Image.open(f).convert("RGB")
                    except OSError:
                        if not running:
                            f.unlink(missing_ok=True)
                        continue
                    t = (int(f.stem[1:]) - 1) * every
                    f.unlink(missing_ok=True)
                    got += 1
                    pos = t + every
                    yield t, img
                if not running and not list(Path(folder).glob("f*.jpg")):
                    break
                if not ready:
                    time.sleep(.3)
        finally:
            if proc.poll() is None:
                if paused:
                    proc.send_signal(signal.SIGCONT)
                proc.kill()
        if proc.returncode == 0 or refresh is None or (length and pos - start >= length):
            return
        tries = tries + 1 if got == 0 else 1
        if tries > 5:
            print("  Stream kept failing; stopping this video here.")
            return
        print(f"  Stream broke at {pos:.0f}s; reconnecting...")
        time.sleep(10 * tries)
        try:
            media, headers = refresh()
        except Exception as e:  # noqa: BLE001
            print("  Could not reconnect:", e)


def screenshots(folder):
    for i, f in enumerate(sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg"))):
        yield i, Image.open(f).convert("RGB")


def run(images, name, reader):
    base = out_dir() / re.sub(r"[^A-Za-z0-9_-]+", "-", name)[:60]
    events_path, trades_path = Path(str(base) + "-events.csv"), Path(str(base) + "-trades.csv")
    tracker, last, round_state = Tracker(), None, {}
    seen = 0
    with events_path.open("w", newline="") as ef, trades_path.open("w", newline="") as tf:
        ew, tw = csv.DictWriter(ef, EVENT_FIELDS, extrasaction="ignore"), csv.DictWriter(tf, TRADE_FIELDS, extrasaction="ignore")
        ew.writeheader(); tw.writeheader()
        for t, img in images:
            seen += 1
            r, _ = reader.read(img)
            ptb = r.get("price_to_beat")
            if ptb and ptb != round_state.get("price_to_beat"):
                round_state = dict(price_to_beat=ptb)                     # a new round started
            if r.get("decision") and r["decision"] != "WAITING" and "first_decision" not in round_state:
                round_state.update(first_decision=r["decision"], entry_timer=r.get("timer"))
            key = {k: r.get(k) for k in EVENT_FIELDS if k != "video_seconds"}
            if key != last:
                ew.writerow(dict(key, video_seconds=t)); ef.flush()
                last = key
            for trade in tracker.update(t, r):
                trade.setdefault("entry_timer", round_state.get("entry_timer"))
                trade.setdefault("first_decision", round_state.get("first_decision"))
                tw.writerow(trade); tf.flush()
                print(f"  {trade['result']:4s} at {trade['video_seconds']:>6}s  W/L {trade['wins']}/{trade['losses']}  "
                      f"{trade.get('side') or ''} entry {trade.get('entry')}  pnl {trade.get('pnl')}")
            if tracker.pending is not None and "entry_timer" not in tracker.pending:
                tracker.pending.update(entry_timer=round_state.get("entry_timer"), first_decision=round_state.get("first_decision"))
            if seen % 50 == 0:
                print(f"  ...{seen} frames read, {len(tracker.trades)} trades, {tracker.rejected} unreadable changes skipped")
        for trade in tracker.flush():
            tw.writerow(trade)
    print(f"Done: {len(tracker.trades)} trades from {seen} frames -> {trades_path.name}")
    return trades_path


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__)
        return 1
    every = 2
    if "--every" in argv:
        every = float(argv[argv.index("--every") + 1])
    target = argv[0]
    reader = Reader()
    print("Reading engine:", reader.engine)
    if reader.engine == "tesseract":
        import shutil
        if not shutil.which("tesseract"):
            print("No text reader found. On a Mac the built-in one should load; if not, install Tesseract")
            print("(https://tesseract-ocr.github.io) and run again.")
            return 1
    path = Path(os.path.expanduser(target))
    if path.is_dir():
        return 0 if run(screenshots(path), path.name, reader) else 1
    links = [l.strip() for l in path.read_text().splitlines() if l.strip() and not l.startswith("#")] if path.is_file() and path.suffix == ".txt" else [target]
    for link in links:
        with tempfile.TemporaryDirectory() as tmp:
            if Path(os.path.expanduser(link)).is_file():
                media, name = str(Path(os.path.expanduser(link))), Path(link).stem
            else:
                info = source_info(link)
                media, name = info["url"], f"{info['id']}-{info['title']}"
                (out_dir() / (re.sub(r'[^A-Za-z0-9_-]+', '-', name)[:60] + "-info.json")).write_text(json.dumps(
                    {k: info[k] for k in ("title", "id", "start", "live", "duration")} | dict(link=link)))
                print(f"Video: {info['title']} ({'LIVE' if info['live'] else str(round((info['duration'] or 0) / 60)) + ' min'})")
            run(frames(media, every, tmp), name, reader)
    return 0


if __name__ == "__main__":
    sys.exit(main())

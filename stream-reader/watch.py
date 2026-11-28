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
    with yt_dlp.YoutubeDL(dict(quiet=True, format="bestvideo[height<=1080][ext=mp4]/bestvideo[height<=1080]/best")) as y:
        info = y.extract_info(link, download=False)
    return dict(url=info["url"], title=info.get("title", "video"), id=info.get("id", "video"),
                start=info.get("release_timestamp") or info.get("timestamp"), live=bool(info.get("is_live")),
                duration=info.get("duration"))


def frames(media, every, folder):
    """Yield (seconds, image) every `every` seconds from a video address or file, using ffmpeg."""
    cmd = [ffmpeg(), "-loglevel", "error", "-i", media, "-vf", f"fps=1/{every}", "-q:v", "3", str(Path(folder) / "f%07d.jpg")]
    proc = subprocess.Popen(cmd)
    done, n = set(), 0
    while True:
        files = sorted(Path(folder).glob("f*.jpg"))
        ready = files[:-1] if proc.poll() is None else files       # the newest file may still be writing
        for f in ready:
            if f in done:
                continue
            n = int(f.stem[1:])
            try:
                img = Image.open(f).convert("RGB")
            except OSError:
                continue
            done.add(f)
            yield (n - 1) * every, img
            f.unlink(missing_ok=True)
        if proc.poll() is not None and all(f in done for f in files):
            break
        time.sleep(.5)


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

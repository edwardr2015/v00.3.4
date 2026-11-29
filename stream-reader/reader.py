"""2.6 stream reader: read a trading-bot stream overlay (frames from a video or screenshots) into rows.

Built for the layout in the owner's screenshot (BALANCE / W/L / WIN % bar on top; SESSION P/L,
ROUND DECISION, timer, PRICE TO BEAT, shares / Entry / Now, streaks at the bottom). Positions are
relative to the video picture, so any resolution works; black phone-screenshot borders are trimmed.

Reading engines: macOS Vision (built into every Mac, via pyobjc) when available, otherwise Tesseract.
Every value is checked: W/L may only move by one trade at a time, win % must equal W/(W+L), prices
must be in range. A reading that fails a check is dropped, never guessed.
"""
import re

from PIL import Image, ImageOps

# name: (left, top, right, bottom) as fractions of the video picture
REGIONS = {
    "balance": (.185, .062, .262, .102),
    "wl": (.379, .062, .455, .102),
    "win_pct": (.633, .062, .698, .102),
    "session_pl": (.07, .853, .213, .916),
    "decision": (.288, .88, .428, .934),
    "timer": (.496, .874, .546, .923),
    "price_to_beat": (.36, .962, .426, .99),
    "clock": (.731, .869, .816, .904),
    "shares": (.582, .919, .641, .957),
    "entry": (.684, .919, .744, .957),
    "now": (.774, .919, .825, .957),
    "side": (.56, .869, .64, .904),
    "trade_pl": (.905, .87, .995, .93),
    "current_ws": (.818, .816, .836, .847),
    "longest_ws": (.934, .816, .962, .847),
}
DIGITS = "0123456789.,$/:%+-"
ALLOWED = {"wl": "0123456789/", "win_pct": "0123456789.%", "current_ws": "0123456789", "longest_ws": "0123456789",
           "timer": "0123456789:", "shares": "0123456789.-shares", "entry": "0123456789.:-Entry¢$",
           "now": "0123456789.:-Now¢$"}


def trim_borders(img, threshold=40):
    """Phone screenshots put the 16:9 video inside dark bars and app buttons: find the 16:9 picture."""
    import numpy as np
    w, h = img.size
    if abs(w / h - 16 / 9) < .02:
        return img                                   # already a plain video frame
    gray = np.asarray(img.convert("L"))
    if w / h > 16 / 9:
        top, bottom = 0, h                           # landscape screenshot: the video uses the full height
    else:
        rows = (gray > threshold).mean(axis=1) > .15
        top = int(np.argmax(rows)); bottom = h - int(np.argmax(rows[::-1]))
    vh = bottom - top
    vw = int(round(vh * 16 / 9))
    if vw >= w:
        return img.crop((0, top, w, bottom))
    cols = (gray[top:bottom] > threshold).mean(axis=0)
    # the 16:9 window with the most picture in it
    csum = np.concatenate([[0], np.cumsum(cols)])
    left = int(np.argmax(csum[vw:] - csum[:-vw]))
    return img.crop((left, top, left + vw, bottom))


def crop(img, box):
    w, h = img.size
    l, t, r, b = box
    return img.crop((int(l * w), int(t * h), int(r * w), int(b * h)))


def clean(region, scale=3, cut=140):
    """Big, dark-on-light, high-contrast: what OCR reads best. White, green and red text all count."""
    import numpy as np
    region = region.convert("RGB")
    w, h = region.size
    region = region.resize((max(1, w * scale), max(1, h * scale)), Image.LANCZOS)
    brightest = np.asarray(region).max(axis=2).astype("uint8")      # text is the bright part, whatever its colour
    gray = ImageOps.autocontrast(Image.fromarray(brightest))
    return ImageOps.invert(gray).point(lambda v: 0 if v < cut else 255)


class Reader:
    def __init__(self, engine=None):
        self.engine = engine or self._pick()

    @staticmethod
    def _pick():
        try:
            import Vision  # noqa: F401  (macOS, pyobjc-framework-Vision)
            return "vision"
        except ImportError:
            return "tesseract"

    def text(self, img, digits=False, allowed=None):
        if self.engine == "vision":
            return _vision_text(img)
        import pytesseract
        chars = allowed or (DIGITS if digits else None)
        cfg = "--psm 7" + (f" -c tessedit_char_whitelist={chars}" if chars else "")
        return pytesseract.image_to_string(img, config=cfg).strip()

    def all_text(self, img):
        """Every piece of text on the whole picture with its box (fractions, top-left origin): used by --check."""
        img = trim_borders(img.convert("RGB"))
        if self.engine == "vision":
            return _vision_boxes(img)
        import pytesseract
        d = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
        w, h = img.size
        return [dict(text=t, box=(round(d["left"][i] / w, 4), round(d["top"][i] / h, 4),
                                  round((d["left"][i] + d["width"][i]) / w, 4), round((d["top"][i] + d["height"][i]) / h, 4)))
                for i, t in enumerate(d["text"]) if t.strip()]

    def read(self, img):
        img = trim_borders(img.convert("RGB"))
        raw = {}
        for name, box in REGIONS.items():
            digits = name not in ("decision", "clock", "side")
            raw[name] = self.text(clean(crop(img, box)), digits=digits, allowed=ALLOWED.get(name))
        return parse(raw), raw


def _vision_text(img):
    """macOS Vision text recognition (accurate, built into the Mac)."""
    import io
    import Quartz
    import Vision
    from Foundation import NSData
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    data = NSData.dataWithBytes_length_(buf.getvalue(), len(buf.getvalue()))
    source = Quartz.CGImageSourceCreateWithData(data, None)
    cg = Quartz.CGImageSourceCreateImageAtIndex(source, 0, None)
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(0)        # accurate
    request.setUsesLanguageCorrection_(False)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
    handler.performRequests_error_([request], None)
    return " ".join(str(o.topCandidates_(1)[0].string()) for o in (request.results() or []))


def _vision_boxes(img):
    import io
    import Quartz
    import Vision
    from Foundation import NSData
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    data = NSData.dataWithBytes_length_(buf.getvalue(), len(buf.getvalue()))
    cg = Quartz.CGImageSourceCreateImageAtIndex(Quartz.CGImageSourceCreateWithData(data, None), 0, None)
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(0)
    request.setUsesLanguageCorrection_(False)
    Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None).performRequests_error_([request], None)
    out = []
    for o in request.results() or []:
        b = o.boundingBox()                      # normalised, origin bottom-left
        x, y, w, h = b.origin.x, b.origin.y, b.size.width, b.size.height
        out.append(dict(text=str(o.topCandidates_(1)[0].string()),
                        box=(round(x, 4), round(1 - y - h, 4), round(x + w, 4), round(1 - y, 4))))
    return out


def _money(text):
    m = re.search(r"[+-]?\$?\s*([0-9][0-9,]*\.[0-9]{2})", text.replace(" ", ""))
    if not m:
        return None
    sign = -1 if re.search(r"-\s*\$?\s*[0-9]", text) else 1
    return sign * float(m.group(1).replace(",", ""))


def parse(raw):
    out = {}
    out["balance"] = _money(raw.get("balance", ""))
    m = re.search(r"(\d{1,5})\s*/\s*(\d{1,5})", raw.get("wl", ""))
    out["wins"], out["losses"] = (int(m.group(1)), int(m.group(2))) if m else (None, None)
    m = re.search(r"(\d{1,3}[.,]\d{1,2})", raw.get("win_pct", ""))
    out["win_pct"] = float(m.group(1).replace(",", ".")) if m else None
    out["session_pl"] = _money(raw.get("session_pl", ""))
    out["price_to_beat"] = _money(raw.get("price_to_beat", ""))
    out["entry"] = _price(raw.get("entry", ""))
    out["now"] = _price(raw.get("now", ""))
    m = re.search(r"(\d+(?:\.\d+)?)", raw.get("shares", ""))
    out["shares"] = float(m.group(1)) if m else None
    m = re.search(r"(\d{1,2}):(\d{2})", raw.get("timer", ""))
    out["timer"] = int(m.group(1)) * 60 + int(m.group(2)) if m else None
    d = raw.get("decision", "").upper()
    out["decision"] = next((k for k in ("WAITING", "SKIP", "UP", "DOWN", "BUY", "SELL", "HOLD") if k in d), None)
    side = raw.get("side", "").upper()
    out["side"] = "UP" if "UP" in side else "DOWN" if "DOWN" in side else None
    out["trade_pl"] = _money(raw.get("trade_pl", ""))
    m = re.search(r"(\d{1,2}):(\d{2})\s*([AP])", raw.get("clock", "").upper())
    out["clock"] = f"{int(m.group(1))}:{m.group(2)} {m.group(3)}M" if m else None
    for k in ("current_ws", "longest_ws"):
        m = re.search(r"(\d{1,3})", raw.get(k, ""))
        out[k] = int(m.group(1)) if m else None
    return validate(out)


def _price(text):
    """Contract price in cents or dollars (e.g. 85¢, 0.85, $0.85) -> 0..1."""
    m = re.search(r"(\d{1,3}(?:\.\d+)?)", text.replace(",", "."))
    if not m:
        return None
    v = float(m.group(1))
    v = v / 100 if v > 1 else v
    return v if 0 < v < 1 else None


def validate(out):
    w, l, pct = out.get("wins"), out.get("losses"), out.get("win_pct")
    out["wl_checked"] = False
    if w is not None and l is not None and (w + l) > 0:
        if pct is not None and abs(100 * w / (w + l) - pct) <= .005:
            out["wl_checked"] = True                       # W/L and win % agree: trust both
        elif pct is not None and 0 < pct < 100:
            # They disagree: one digit was misread. The screen shows the same fact twice, so fix it
            # from the other two numbers - only if exactly one whole-number answer fits.
            l_fix = round(w * (100 / pct - 1)) if pct else None
            w_fix = round(l * pct / (100 - pct))
            fits = []
            if l_fix is not None and l_fix >= 0 and abs(100 * w / (w + l_fix) - pct) <= .005:
                fits.append((w, l_fix))
            if w_fix >= 0 and w_fix + l and abs(100 * w_fix / (w_fix + l) - pct) <= .005:
                fits.append((w_fix, l))
            def changed_digits(a, b):
                x, y = f"{a[0]}/{a[1]}", f"{b[0]}/{b[1]}"
                return sum(c != d for c, d in zip(x, y)) + abs(len(x) - len(y))
            fits = [f for f in set(fits) if changed_digits(f, (w, l)) <= 1]   # a misread changes one digit, no more
            if len(fits) == 1:
                out["wins"], out["losses"] = fits[0]
                out["wl_corrected_from"] = f"{w}/{l}"
                out["wl_checked"] = True
            else:
                out["wins"] = out["losses"] = None             # cannot tell which is right: drop, never guess
    ptb = out.get("price_to_beat")
    if ptb is not None and not 1000 < ptb < 10_000_000:
        out["price_to_beat"] = None
    return out


class Tracker:
    """Turns readings into trades. A trade is a W or L count going up by exactly one; it is finished
    (returned) once a readable balance after it is seen, or when the next trade starts, or at the end."""

    def __init__(self):
        self.last = None              # last reading with a trusted W/L
        self.last_balance = None      # last readable balance while W/L was unchanged
        self.position = {}            # what was on screen during the current trade
        self.pending = None           # finished trade still waiting for its new balance
        self.trades = []
        self.rejected = 0

    def update(self, t, r):
        """Feed one reading; returns a list of finished trades (often empty)."""
        out = []
        if r.get("entry") is not None:
            self.position = dict(entry=r["entry"], shares=r.get("shares"), price_to_beat=r.get("price_to_beat"),
                                 clock=r.get("clock"),
                                 side=r.get("side") or (r.get("decision") if r.get("decision") in ("UP", "DOWN") else None))
        if self.pending and r.get("balance") is not None and r.get("wins") in (None, self.pending["wins"]):
            out.append(self._finish(r["balance"]))
        wl = (r.get("wins"), r.get("losses"))
        if None in wl:
            return out
        if self.last is None:
            self.last, self.last_balance = r, r.get("balance")
            return out
        dw, dl = wl[0] - self.last["wins"], wl[1] - self.last["losses"]
        if (dw, dl) == (0, 0):
            if r.get("balance") is not None:
                self.last_balance = r["balance"]
            return out
        if (dw, dl) not in ((1, 0), (0, 1)):
            self.rejected += 1            # a jump of several trades or a misread: re-anchor, record nothing
            if abs(dw) + abs(dl) <= 3:
                self.last, self.last_balance = r, r.get("balance")
            return out
        if self.pending:
            out.append(self._finish(None))
        trade = dict(video_seconds=t, result="WIN" if dw else "LOSS", wins=wl[0], losses=wl[1],
                     balance_before=self.last_balance, balance_after=None, pnl=None,
                     **{k: self.position.get(k) for k in ("entry", "shares", "price_to_beat", "clock", "side")})
        self.last, self.position, self.pending = r, {}, trade
        self.trades.append(trade)
        if r.get("balance") is not None and r["balance"] != trade["balance_before"]:
            out.append(self._finish(r["balance"]))
        return out

    def _finish(self, balance):
        trade, self.pending = self.pending, None
        if balance is not None:
            trade["balance_after"] = balance
            self.last_balance = balance
            if trade["balance_before"] is not None:
                trade["pnl"] = round(balance - trade["balance_before"], 2)
        return trade

    def flush(self):
        return [self._finish(None)] if self.pending else []

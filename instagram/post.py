#!/usr/bin/env python3
"""Instagram-Posting-Bot fuer @altersvorsorge.klar.

Postet direkt ueber die offizielle Instagram Graph API (kostenlos), ohne
Drittanbieter. Liest instagram/queue.json, postet hoechstens einen Feed-Post
pro Tag ab POST_TIME (Europe/Berlin) und schreibt den Status zurueck.

Benoetigte Umgebungsvariablen (als GitHub-Secrets hinterlegt):
  IG_USER_ID       Instagram-Business-Konto-ID (z. B. 17841480874092598)
  IG_ACCESS_TOKEN  Zugriffstoken mit instagram_content_publish
Optional:
  GRAPH_HOST       graph.facebook.com oder graph.instagram.com (sonst automatisch)
  GRAPH_VERSION    Standard v23.0
  POST_TIME        Standard 18:41

Aufruf:
  python instagram/post.py               normaler Lauf
  python instagram/post.py --check       nur Queue und Bilder pruefen, kein Token noetig
  python instagram/post.py --health      Token und Konto pruefen, nichts posten
  python instagram/post.py --now         Zeitfenster ignorieren (Tageslimit bleibt)
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.abspath(__file__))
QUEUE = os.path.join(ROOT, "queue.json")
TZ = ZoneInfo("Europe/Berlin")
LINK_RE = re.compile(r"(https?://|www\.|\b[a-z0-9-]+\.(de|com|net|org|io)\b)", re.I)


def log(msg):
    print(msg, flush=True)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(msg + "\n\n")


def set_output(key, value):
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(f"{key}={value}\n")


def load_queue():
    with open(QUEUE, encoding="utf-8") as f:
        return json.load(f)


def save_queue(q):
    with open(QUEUE, "w", encoding="utf-8") as f:
        json.dump(q, f, ensure_ascii=False, indent=2)
        f.write("\n")


# ---------- Pruefungen (ohne Token) ----------

def check_image(url):
    req = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            ctype = r.headers.get("Content-Type", "")
            if r.status != 200:
                return f"HTTP {r.status}"
            if not (ctype.startswith("image/jpeg") or ctype.startswith("image/png")
                    or ctype.startswith("application/octet-stream")):
                return f"kein JPEG ({ctype})"
    except Exception as e:  # noqa: BLE001
        return f"nicht abrufbar ({e})"
    return None


def validate_post(p):
    errors = []
    cap = p.get("caption", "")
    if not cap.strip():
        errors.append("Caption leer")
    if len(cap) > 2200:
        errors.append(f"Caption zu lang ({len(cap)} > 2200)")
    if cap.count("#") > 30:
        errors.append("mehr als 30 Hashtags")
    if LINK_RE.search(cap):
        errors.append("Caption enthaelt einen Link (Regel: keine Links)")
    imgs = p.get("images", [])
    t = p.get("type")
    if t == "IMAGE" and len(imgs) != 1:
        errors.append("IMAGE braucht genau 1 Bild")
    elif t == "CAROUSEL" and not 2 <= len(imgs) <= 10:
        errors.append("CAROUSEL braucht 2-10 Bilder")
    elif t not in ("IMAGE", "CAROUSEL"):
        errors.append(f"unbekannter Typ {t}")
    for u in imgs:
        err = check_image(u)
        if err:
            errors.append(f"Bild {u}: {err}")
    return errors


# ---------- Graph API ----------

class Graph:
    def __init__(self):
        self.token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
        self.user = os.environ.get("IG_USER_ID", "").strip()
        if not self.token or not self.user:
            raise SystemExit("FEHLER: Secrets IG_USER_ID und/oder IG_ACCESS_TOKEN fehlen.")
        host = os.environ.get("GRAPH_HOST", "").strip()
        if not host:
            host = "graph.instagram.com" if self.token.startswith("IG") else "graph.facebook.com"
        ver = os.environ.get("GRAPH_VERSION", "").strip() or "v23.0"
        self.base = f"https://{host}/{ver}"

    def call(self, method, path, params=None):
        params = dict(params or {})
        params["access_token"] = self.token
        url = f"{self.base}/{path}"
        data = None
        if method == "GET":
            url += "?" + urllib.parse.urlencode(params)
        else:
            data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(url, data=data, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            try:
                err = json.loads(body).get("error", {})
                msg = f"{err.get('type')} {err.get('code')}: {err.get('message')}"
            except Exception:  # noqa: BLE001
                msg = body[:300]
            raise RuntimeError(f"Graph API {method} {path} -> HTTP {e.code}: {msg}") from None
        except urllib.error.URLError as e:
            raise RuntimeError(f"Graph API nicht erreichbar: {e.reason}") from None

    def health(self):
        return self.call("GET", self.user, {"fields": "username,media_count"})

    def recent(self):
        return self.call("GET", f"{self.user}/media",
                         {"fields": "id,caption,permalink,timestamp", "limit": 15}).get("data", [])

    def wait_ready(self, cid):
        for _ in range(30):
            st = self.call("GET", cid, {"fields": "status_code"}).get("status_code")
            if st == "FINISHED":
                return
            if st in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"Container {cid} Status {st}")
            time.sleep(5)
        raise RuntimeError(f"Container {cid} nach 150 s nicht fertig")

    def publish(self, p):
        if p["type"] == "IMAGE":
            cid = self.call("POST", f"{self.user}/media",
                            {"image_url": p["images"][0], "caption": p["caption"]})["id"]
        else:
            children = []
            for u in p["images"]:
                c = self.call("POST", f"{self.user}/media",
                              {"image_url": u, "is_carousel_item": "true"})["id"]
                self.wait_ready(c)
                children.append(c)
            cid = self.call("POST", f"{self.user}/media",
                            {"media_type": "CAROUSEL", "children": ",".join(children),
                             "caption": p["caption"]})["id"]
        self.wait_ready(cid)
        mid = self.call("POST", f"{self.user}/media_publish", {"creation_id": cid})["id"]
        link = self.call("GET", mid, {"fields": "permalink"}).get("permalink", "")
        return mid, link


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()[:120]


# ---------- Ablauf ----------

def main():
    args = set(sys.argv[1:])
    q = load_queue()
    posts = q["posts"]
    now = datetime.now(TZ)

    candidates = [p for p in posts if p.get("status") == "offen"]
    log(f"**Lauf {now:%d.%m.%Y %H:%M} (Berlin)** – offen: {len(candidates)}")

    # Queue-Pruefung
    bad = {}
    for p in candidates:
        errs = validate_post(p)
        if errs:
            bad[p["nr"]] = errs
            log(f"Nº {p['nr']}: " + "; ".join(errs))
    set_output("open_count", str(len(candidates)))

    if "--check" in args:
        log("Pruefung beendet." if not bad else f"{len(bad)} Eintrag/Eintraege fehlerhaft.")
        sys.exit(1 if bad else 0)

    g = Graph()
    info = g.health()
    log(f"Konto: @{info.get('username')} ({info.get('media_count')} Beitraege) – Token gueltig.")
    if "--health" in args:
        return

    today = now.date().isoformat()
    if any((p.get("posted_at") or "").startswith(today) for p in posts):
        log("Heute wurde schon gepostet – nichts zu tun.")
        return
    hh, mm = (os.environ.get("POST_TIME") or "18:41").split(":")
    if "--now" not in args and (now.hour, now.minute) < (int(hh), int(mm)):
        log(f"Noch vor {hh}:{mm} Uhr – nichts zu tun.")
        return

    nxt = None
    for p in candidates:
        if p.get("faktencheck") != "freigegeben" or p["nr"] in bad:
            continue
        nb = p.get("not_before")
        if nb and datetime.fromisoformat(nb).replace(tzinfo=TZ) > now:
            continue
        nxt = p
        break
    if not nxt:
        log("Kein postbarer Eintrag (alle gesperrt, nicht freigegeben oder terminiert).")
        set_output("queue_empty", "true")
        return

    # Doppel-Post-Schutz: steht die Caption schon auf Instagram?
    for m in g.recent():
        if norm(m.get("caption")) == norm(nxt["caption"]):
            nxt.update(status="online", media_id=m["id"], permalink=m.get("permalink", ""),
                       posted_at=m.get("timestamp", today))
            save_queue(q)
            log(f"Nº {nxt['nr']} war schon online ({m.get('permalink')}) – nur Status nachgetragen.")
            set_output("posted", nxt["nr"])
            return

    mid, link = g.publish(nxt)
    nxt.update(status="online", media_id=mid, permalink=link,
               posted_at=datetime.now(TZ).isoformat(timespec="minutes"))
    save_queue(q)
    log(f"✅ Nº {nxt['nr']} online: {link} (media_id {mid})")
    set_output("posted", nxt["nr"])
    set_output("open_count", str(len(candidates) - 1))


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as e:
        log(f"❌ {e}")
        sys.exit(1)

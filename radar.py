#!/usr/bin/env python3
"""Radar KabarIndiSini — ambil berita dari banyak feed subkultur, jadikan satu halaman.

Pakai:  python3 radar.py            (hasil: radar.html di folder yang sama)
        python3 radar.py --days 3   (hanya berita 3 hari terakhir)
Tidak perlu install apa pun, cukup Python 3.9+.
"""
import argparse
import html
import json
import re
import ssl
import sys
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"
NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "media": "http://search.yahoo.com/mrss/",
    "content": "http://purl.org/rss/1.0/modules/content/",
    "dc": "http://purl.org/dc/elements/1.1/",
}
MAX_PER_SOURCE = 30


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"})
    ctx = ssl.create_default_context()
    try:
        import certifi  # opsional, membantu di beberapa Mac
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    with urllib.request.urlopen(req, timeout=20, context=ctx) as r:
        return r.read()


def text_of(el):
    return (el.text or "").strip() if el is not None else ""


def strip_html(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s or "", flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    # buang ekor khas WordPress / Reddit
    s = re.sub(r"(The post .*? appeared first on .*?\.?$)|(submitted by .*$)", "", s).strip()
    return s


def first_img(s):
    m = re.search(r"<img[^>]+src=[\"']([^\"']+)", s or "", re.I)
    return html.unescape(m.group(1)) if m else ""


def parse_date(s):
    if not s:
        return None
    s = s.strip()
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        d = None
        for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                d = datetime.strptime(s.replace("Z", "+00:00"), fmt)
                break
            except Exception:
                continue
        if d is None:
            try:
                d = datetime.fromisoformat(s.replace("Z", "+00:00"))
            except Exception:
                return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d


def find_image(item):
    for tag in ("media:content", "media:thumbnail"):
        for el in item.findall(tag, NS):
            url = el.get("url")
            if url and (el.get("medium") in (None, "image") or tag == "media:thumbnail"):
                return url
    grp = item.find("media:group", NS)
    if grp is not None:
        for tag in ("media:thumbnail", "media:content"):
            el = grp.find(tag, NS)
            if el is not None and el.get("url"):
                return el.get("url")
    enc = item.find("enclosure")
    if enc is not None and (enc.get("type") or "").startswith("image"):
        return enc.get("url")
    return ""


def lenient_xml(raw):
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        s = raw.decode("utf-8", "replace")
        s = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", s)
        s = re.sub(r"&(?!(?:[a-zA-Z]+|#\d+|#x[0-9a-fA-F]+);)", "&amp;", s)
        s = re.sub(r"^\s+", "", s)
        return ET.fromstring(s.encode("utf-8"))


def parse_feed(raw, src):
    root = lenient_xml(raw)
    out = []
    items = root.findall("./channel/item") or root.findall(".//item")
    if items:  # RSS
        for it in items[:MAX_PER_SOURCE]:
            body = text_of(it.find("content:encoded", NS)) or text_of(it.find("description"))
            out.append({
                "title": strip_html(text_of(it.find("title"))),
                "link": text_of(it.find("link")) or text_of(it.find("guid")),
                "date": parse_date(text_of(it.find("pubDate")) or text_of(it.find("dc:date", NS))),
                "summary": strip_html(text_of(it.find("description")) or body),
                "image": find_image(it) or first_img(body),
            })
    else:  # Atom
        for it in root.findall("atom:entry", NS)[:MAX_PER_SOURCE]:
            link = ""
            for l in it.findall("atom:link", NS):
                if l.get("rel") in (None, "alternate"):
                    link = l.get("href")
                    break
            body = text_of(it.find("atom:content", NS)) or text_of(it.find("atom:summary", NS))
            out.append({
                "title": strip_html(text_of(it.find("atom:title", NS))),
                "link": link,
                "date": parse_date(text_of(it.find("atom:published", NS)) or text_of(it.find("atom:updated", NS))),
                "summary": strip_html(text_of(it.find("atom:summary", NS)) or body),
                "image": find_image(it) or first_img(body),
            })
    for o in out:
        o["source"] = src["name"]
        o["category"] = src["category"]
        if len(o["summary"]) > 260:
            o["summary"] = o["summary"][:257].rsplit(" ", 1)[0] + "…"
    return [o for o in out if o["title"] and o["link"]]


def grab(src):
    try:
        return src, parse_feed(fetch(src["url"]), src), None
    except Exception as e:
        return src, [], f"{type(e).__name__}: {str(e)[:120]}"


# ---------- topik yang lagi rame (nama yang muncul di beberapa sumber sekaligus) ----------
EXTRA_STOP = set("""january february march april may june july august september october november december
monday tuesday wednesday thursday friday saturday sunday today tonight tomorrow yesterday christmas holiday
new the a an and of in on at for to with from by is are this that his her their our your watch listen
exclusive premiere premieres review interview video trailer album single ep lp tour festival""".split())
JOIN = {"&", "of", "the", "x", "and", "de", "van", "von", "la"}
WORD = re.compile(r"[A-Za-z0-9\u00C0-\u024F][\w\u00C0-\u024F'’&\.\-]*")


def _norm(w):
    w = re.sub(r"['’]s$", "", w).strip(".'’-")
    return w


def trending(items, now):
    # kata yang pernah muncul huruf kecil di mana pun = kata umum, bukan nama
    common = set()
    for i in items:
        for w in WORD.findall(i["title"] + " " + i["summary"]):
            if w[:1].islower():
                common.add(_norm(w).lower())

    def is_name(w):
        if not w or w.lower() in EXTRA_STOP or w.isdigit():
            return False
        if w.isupper() and len(w) >= 2:
            return True
        return w[:1].isupper() and len(w) >= 3 and w.lower() not in common

    recent = [i for i in items if i["date"] and now - i["date"] < timedelta(hours=72)]
    srcs, display = defaultdict(set), {}
    for it in recent:
        toks = [_norm(w) for w in WORD.findall(it["title"])]
        cands, run = set(), []

        def flush():
            while run and run[-1].lower() in JOIN:
                run.pop()
            if run:
                cands.add(" ".join(run))
                # semua potongan 1–3 kata, supaya "Mick Jagger" cocok walau judulnya "Mick Jagger Rolling Stones"
                for a in range(len(run)):
                    for b in range(a + 1, min(a + 3, len(run)) + 1):
                        part = run[a:b]
                        if part[0].lower() in JOIN or part[-1].lower() in JOIN:
                            continue
                        cands.add(" ".join(part))
            run.clear()

        for t in toks:
            if is_name(t):
                run.append(t)
            elif run and t.lower() in JOIN:
                run.append(t)
            else:
                flush()
        flush()
        for c in cands:
            srcs[c.lower()].add(it["source"])
            display.setdefault(c.lower(), c)

    scored = [(len(v), k) for k, v in srcs.items() if len(v) >= 2]
    scored.sort(key=lambda x: (-x[0], -len(x[1].split()), x[1]))
    picked = []
    for n, k in scored:
        # lewati potongan dari frasa yang sudah dipilih (mis. "Mick" kalau sudah ada "Mick Jagger")
        if any(k in p.split() or k in p for pn, p in picked if " " in p and pn >= n - 1):
            continue
        # lewati frasa panjang kalau inti katanya sudah dipilih dengan skor lebih tinggi
        if " " in k and any(p in k.split() and pn > n for pn, p in picked):
            continue
        # lewati gabungan dua nama yang sudah ada (mis. "Jagger Bruce Springsteen")
        if " " in k and any(" " in p and p in k for pn, p in picked):
            continue
        picked.append((n, k))
        if len(picked) >= 24:
            break
    return [{"term": display[k], "sources": n} for n, k in picked]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--out", default=str(HERE / "radar.html"))
    args = ap.parse_args()

    cfg = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
    sources = cfg["sources"]
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=args.days)

    print(f"Mengambil {len(sources)} sumber…")
    items, failed, ok = [], [], []
    with ThreadPoolExecutor(max_workers=12) as ex:
        for src, got, err in ex.map(grab, sources):
            if err:
                failed.append({"name": src["name"], "error": err})
                print(f"  ✗ {src['name']}: {err}")
            else:
                ok.append({"name": src["name"], "category": src["category"], "count": len(got)})
                print(f"  ✓ {src['name']}: {len(got)}")
                items.extend(got)

    filt = cfg.get("filters", {})
    def terms_re(terms):
        # cocokkan kata utuh: "deal" kena "deal"/"deals", tapi tidak kena "ideal"
        parts = [(r"(?<!\w)" if t[0].isalnum() else "") + re.escape(t.lower()) + (r"(?!\w)" if t[-1].isalnum() else "")
                 for t in (x.strip() for x in terms) if t]
        return re.compile("|".join(parts) or r"(?!x)x")
    hide_re = terms_re(filt.get("hide", []))
    boost_re = terms_re(filt.get("boost", []))
    hidden = 0

    seen, kept = set(), []
    for it in items:
        if hide_re.search(it["title"].lower()):
            hidden += 1
            continue
        it["boost"] = bool(boost_re.search((it["title"] + " " + it["summary"]).lower()))
        key = it["link"].split("?")[0].rstrip("/")
        if key in seen:
            continue
        seen.add(key)
        if it["date"] and it["date"] < cutoff:
            continue
        kept.append(it)
    kept.sort(key=lambda i: i["date"] or datetime(1970, 1, 1, tzinfo=timezone.utc), reverse=True)

    trend = trending(kept, now)

    import extras
    print("Fitur tambahan…")
    history = extras.history_today()
    brief = extras.ai_brief(kept, trend, now)
    out_dir = Path(args.out).resolve().parent
    if brief:
        (out_dir / "brief.json").write_text(json.dumps(brief, ensure_ascii=False), encoding="utf-8")
    (out_dir / "history.json").write_text(json.dumps(history, ensure_ascii=False), encoding="utf-8")

    data = {
        "generated": now.isoformat(),
        "days": args.days,
        "categories": list(dict.fromkeys(s["category"] for s in sources)),
        "items": [{**i, "date": i["date"].isoformat() if i["date"] else None} for i in kept],
        "trending": trend,
        "ok": ok,
        "failed": failed,
        "hidden": hidden,
        "history": history,
        "brief": brief,
    }
    tpl = (HERE / "template.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    Path(args.out).write_text(tpl.replace("__RADAR_DATA__", payload), encoding="utf-8")
    print(f"\nSelesai: {len(kept)} berita ({hidden} disembunyikan filter), {len(trend)} topik rame, {len(failed)} sumber gagal.")
    print(f"Buka: {args.out}")


if __name__ == "__main__":
    sys.exit(main())

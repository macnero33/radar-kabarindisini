"""Fitur tambahan Radar: "Hari ini dalam sejarah" dan brief AI harian."""
import json
import os
import re
import urllib.parse
import urllib.error
import urllib.request
import time
from datetime import datetime, timedelta, timezone

WIB = timezone(timedelta(hours=7))
UA = "SubcultureRadar/1.0 (radar-bot)"
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
         "September", "Oktober", "November", "Desember"]


def _get_json(url, timeout=60, headers=None, retry_429=False):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 429 and retry_429:
            print("    (dibatasi sementara, mencoba lagi dalam 65 detik…)")
            time.sleep(65)
            return _get_json(url, timeout, headers, retry_429=False)
        raise


def prev_json(name):
    """Ambil file hasil update sebelumnya dari situs yang sudah online (RADAR_PREV_BASE)."""
    base = os.environ.get("RADAR_PREV_BASE")
    if not base:
        return None
    try:
        return _get_json(base.rstrip("/") + "/" + name, timeout=20)
    except Exception:
        return None


def today_wib():
    return datetime.now(WIB)


# ===================== HARI INI DALAM SEJARAH =====================
ALBUM_QUERY = """
SELECT ?album ?albumLabel ?artistLabel ?date ?sl ?article WHERE {
  ?album wdt:P31 wd:Q482994 ; p:P577 ?st ; wikibase:sitelinks ?sl .
  ?st psv:P577 [ wikibase:timeValue ?date ; wikibase:timePrecision 11 ] .
  FILTER(?sl >= 5)
  FILTER(MONTH(?date) = %d && DAY(?date) = %d)
  OPTIONAL { ?album wdt:P175 ?artist }
  OPTIONAL { ?article schema:about ?album ; schema:isPartOf <https://en.wikipedia.org/> }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en,mul,id". }
} ORDER BY DESC(?sl) LIMIT 40
"""

# pekerjaan yang relevan untuk media subkultur
PEOPLE_RE = re.compile(r"\b(musician|singer|rapper|guitarist|drummer|bassist|keyboardist|songwriter|vocalist|band|composer|DJ|"
                       r"record producer|skateboarder|graffiti|street artist|painter|illustrator|fashion designer|designer|"
                       r"animator|manga|anime|cartoonist|comics?|photographer|film director|video game)\b", re.I)
EVENT_RE = re.compile(r"\b(album|band|concert|festival|single|record label|punk|hip hop|skateboard|anime|manga|MTV|Woodstock)\b")


def _albums(now):
    q = ALBUM_QUERY % (now.month, now.day)
    url = "https://query.wikidata.org/sparql?" + urllib.parse.urlencode({"query": q})
    d = _get_json(url, headers={"Accept": "application/sparql-results+json"}, retry_429=True)
    out, seen = [], set()
    for b in d["results"]["bindings"]:
        title = b["albumLabel"]["value"]
        artist = b.get("artistLabel", {}).get("value", "")
        if re.fullmatch(r"Q\d+", title) or title in seen:
            continue
        if re.fullmatch(r"Q\d+", artist):
            artist = ""
        seen.add(title)
        year = int(b["date"]["value"][:4])
        age = now.year - year
        if age <= 0:
            continue
        link = b.get("article", {}).get("value") or b["album"]["value"]
        who = f" dari {artist}" if artist else ""
        out.append({
            "kind": "album", "year": year, "age": age, "round": age % 5 == 0,
            "title": f"{title}{who}", "name": title, "artist": artist,
            "summary": f"Album {title}{who} dirilis {now.day} {BULAN[now.month-1]} {year}, tepat {age} tahun lalu.",
            "link": link, "popularity": int(b["sl"]["value"]),
        })
    # angka bulat (10, 20, 25, 30…) dulu, lalu yang paling terkenal
    return out[:12]


def _people(now):
    d = _get_json(f"https://en.wikipedia.org/api/rest_v1/feed/onthisday/all/{now.month:02d}/{now.day:02d}")
    out = []
    for kind, rx in (("lahir", PEOPLE_RE), ("wafat", PEOPLE_RE), ("peristiwa", EVENT_RE)):
        src = {"lahir": "births", "wafat": "deaths", "peristiwa": "events"}[kind]
        for e in d.get(src, []):
            text, year = e.get("text", ""), e.get("year")
            if not year or not rx.search(text):
                continue
            if year < (1940 if kind == "lahir" else 1950):
                continue  # fokus ke tokoh/peristiwa yang masih relevan untuk scene sekarang
            page = (e.get("pages") or [{}])[0]
            link = page.get("content_urls", {}).get("desktop", {}).get("page", "")
            if not link:
                continue
            age = now.year - year
            name = text.split(",")[0].strip()
            if kind == "lahir":
                summary = f"{text}. Lahir {now.day} {BULAN[now.month-1]} {year}, hari ini berulang tahun ke-{age}."
            elif kind == "wafat":
                summary = f"{text}. Wafat {now.day} {BULAN[now.month-1]} {year} ({age} tahun lalu)."
            else:
                summary = f"{now.day} {BULAN[now.month-1]} {year} ({age} tahun lalu): {text}"
            out.append({"kind": kind, "year": year, "age": age, "round": age % 5 == 0 and kind != "lahir",
                        "title": name if kind != "peristiwa" else text[:90], "name": name, "artist": "",
                        "summary": summary, "link": link, "popularity": 0})
    return out


def history_today():
    now = today_wib()
    prev = prev_json("history.json")
    if prev and prev.get("date") == now.strftime("%Y-%m-%d") and any(h["kind"] == "album" for h in prev.get("items", [])):
        print("  ✓ Hari ini dalam sejarah: memakai data hari ini yang sudah ada")
        return prev
    res, errors = [], []
    for fn in (_albums, _people):
        try:
            res += fn(now)
        except Exception as e:
            errors.append(f"{fn.__name__}: {type(e).__name__}: {str(e)[:100]}")
    for e in errors:
        print("  ✗ sejarah", e)
    # album dulu (diurutkan dari yang paling terkenal; ulang tahun angka bulat dapat bonus), lalu wafat, peristiwa, lahir
    order = {"album": 0, "wafat": 1, "peristiwa": 2, "lahir": 3}
    res.sort(key=lambda x: (order[x["kind"]], -x["popularity"] * (1.5 if x["round"] else 1), not x["round"], x["year"]))
    lahir = [h for h in res if h["kind"] == "lahir"][6:]
    res = [h for h in res if h not in lahir][:18]
    for h in res:
        h.update({"source": "Wikidata" if h["kind"] == "album" else "Wikipedia", "category": "Throwback",
                  "date": None, "image": "", "boost": False})
    print(f"  ✓ Hari ini dalam sejarah: {len(res)} entri")
    return {"date": now.strftime("%Y-%m-%d"), "label": f"{now.day} {BULAN[now.month-1]}", "items": res}


# ===================== BRIEF AI HARIAN =====================
JENIS = ["berita", "rilis", "event", "drop", "duka", "explain", "throwback"]

BRIEF_SCHEMA = {
    "type": "object",
    "properties": {
        "ringkasan": {"type": "string"},
        "topik": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id_utama": {"type": "integer"},
                    "id_pendukung": {"type": "array", "items": {"type": "integer"}},
                    "judul": {"type": "string"},
                    "jenis": {"type": "string", "enum": JENIS},
                    "subjek": {"type": "string"},
                    "alasan": {"type": "string"},
                    "angle": {"type": "string"},
                    "hooks": {"type": "array", "items": {"type": "string"}},
                    "slides": {"type": "array", "items": {"type": "string"}},
                    "caption": {"type": "string"},
                    "hashtags": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["id_utama", "id_pendukung", "judul", "jenis", "subjek", "alasan", "angle",
                             "hooks", "slides", "caption", "hashtags"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["ringkasan", "topik"],
    "additionalProperties": False,
}

SYSTEM = """Kamu editor dan copywriter untuk KabarIndiSini, media subkultur di Instagram (musik independen, punk/hardcore, metal, hip hop, elektronik, streetwear, skate, seni, anime/game, internet culture), dengan pembaca anak muda Indonesia.

Gaya bahasa: santai, cerdas, seperti teman nongkrong yang paham scene. Bahasa Indonesia sehari-hari, sapa pembaca dengan "kalian". Kalimat pendek. Istilah scene (moshpit, drop, collab, shoegaze, dll.) tidak diterjemahkan. Hindari clickbait yang menyesatkan dan nada lebay.

Aturan fakta (wajib): pakai HANYA fakta yang ada di daftar berita yang diberikan. Jangan mengarang tanggal, angka, kutipan, nama, atau detail. Kalau sebuah slide butuh detail yang tidak ada di bahan, tulis petunjuk dalam kurung siku, misalnya [CEK: tanggal rilis di artikel]. Untuk kabar duka, nada hormat dan hangat tanpa emoji heboh."""

INSTRUKSI = """Tanggal hari ini: {tanggal}.

Dari daftar berita di bawah (format: [id] kategori | sumber | judul — ringkasan), pilih 5 topik TERBAIK untuk diposting KabarIndiSini hari ini.

Pertimbangkan: relevan untuk pembaca subkultur Indonesia, sedang ramai (lihat daftar "lagi rame" — diberitakan beberapa media), segar (berita 48 jam terakhir lebih baik), dan punya potensi diskusi. Variasikan kategori (jangan 5-5-nya musik kalau ada topik bagus lain). Hindari berita belanja/diskon dan gosip pribadi.

Untuk tiap topik:
- id_utama: id berita utama; id_pendukung: id berita lain yang membahas hal yang sama (boleh kosong)
- judul: judul topik singkat dalam bahasa Indonesia
- jenis: salah satu {jenis}
- subjek: nama band/artis/brand/hal utama
- alasan: 1 kalimat kenapa layak diangkat hari ini
- angle: 1–2 kalimat sudut pandang khas KabarIndiSini (misalnya hubungan dengan scene lokal)
- hooks: 3 kalimat pembuka caption, maks 15 kata, bikin berhenti scroll
- slides: tepat 5 teks slide carousel. Slide 1 = cover, HURUF KAPITAL, maks 10 kata. Slide 2–5 maks 35 kata. Slide 5 = penutup berisi pertanyaan ke pembaca.
- caption: struktur Hook → Inti (apa/siapa/kapan/di mana) → Konteks/angle → Ajakan berkomentar → baris "📰 Sumber: <nama media>". Maks 900 karakter. Jangan tulis hashtag di caption.
- hashtags: 8–12 hashtag, wajib ada #kabarindisini

ringkasan: 2–3 kalimat gambaran besar scene hari ini (apa yang paling ramai).

LAGI RAME (nama yang diberitakan beberapa media sekaligus):
{trending}

DAFTAR BERITA:
{daftar}"""


def ai_brief(items, trending, now_utc):
    """Kembalikan dict brief, atau None kalau tidak ada API key / gagal. Dibuat 1x per hari (WIB)."""
    today = today_wib().strftime("%Y-%m-%d")
    if not os.environ.get("RADAR_FORCE_BRIEF"):
        prev = prev_json("brief.json")
        if prev and prev.get("date") == today and prev.get("topik"):
            print("  ✓ Brief AI: memakai brief hari ini yang sudah ada")
            return prev
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("  · Brief AI dilewati (ANTHROPIC_API_KEY belum diatur)")
        return None
    try:
        import anthropic
    except ImportError:
        print("  · Brief AI dilewati (paket 'anthropic' belum terpasang: pip install anthropic)")
        return None

    # pilih kandidat: 48 jam terakhir, yang diprioritaskan (🔥) dan yang terkait topik rame dulu
    terms = [t["term"].lower() for t in trending]
    def score(it):
        s = 0
        if it["date"] and now_utc - it["date"] < timedelta(hours=48):
            s += 2
        if it.get("boost"):
            s += 2
        if any(t in it["title"].lower() for t in terms):
            s += 3
        return s
    pool = sorted(items, key=lambda i: (score(i), i["date"] or now_utc), reverse=True)[:120]
    daftar = "\n".join(f"[{n}] {i['category']} | {i['source']} | {i['title']} — {i['summary'][:200]}" for n, i in enumerate(pool))
    tren = ", ".join(f"{t['term']} ({t['sources']} media)" for t in trending) or "-"
    now = today_wib()
    prompt = INSTRUKSI.format(tanggal=f"{now.day} {BULAN[now.month-1]} {now.year}", jenis=", ".join(JENIS),
                              trending=tren, daftar=daftar)

    client = anthropic.Anthropic()
    try:
        resp = client.beta.messages.create(
            model="claude-opus-5-5",
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=SYSTEM,
            output_config={"effort": "medium", "format": {"type": "json_schema", "schema": BRIEF_SCHEMA}},
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.AuthenticationError:
        print("  ✗ Brief AI: API key tidak valid")
        return None
    except anthropic.RateLimitError:
        print("  ✗ Brief AI: kena batas pemakaian, coba lagi nanti")
        return None
    except anthropic.APIStatusError as e:
        print(f"  ✗ Brief AI: error API {e.status_code}: {e.message[:150]}")
        return None
    except anthropic.APIConnectionError:
        print("  ✗ Brief AI: gagal terhubung ke API")
        return None

    if resp.stop_reason == "refusal":
        print("  ✗ Brief AI: permintaan ditolak model")
        return None
    if resp.stop_reason == "max_tokens":
        print("  ✗ Brief AI: jawaban terpotong (max_tokens)")
        return None
    text = next((b.text for b in resp.content if b.type == "text"), "")
    data = json.loads(text)

    topik = []
    for t in data["topik"]:
        if not (0 <= t["id_utama"] < len(pool)):
            continue
        main = pool[t["id_utama"]]
        ids = list(dict.fromkeys(k for k in t["id_pendukung"] if 0 <= k < len(pool) and k != t["id_utama"]))
        support = [pool[k] for k in ids]
        t["link"] = main["link"]
        t["sumber"] = [{"source": x["source"], "title": x["title"], "link": x["link"]} for x in [main] + support]
        t["slides"] = (t["slides"] + [""] * 5)[:5]
        t["hashtags"] = [h if h.startswith("#") else "#" + h for h in t["hashtags"]]
        if "#kabarindisini" not in [h.lower() for h in t["hashtags"]]:
            t["hashtags"].insert(0, "#kabarindisini")
        del t["id_utama"], t["id_pendukung"]
        topik.append(t)
    u = resp.usage
    print(f"  ✓ Brief AI: {len(topik)} topik (model {resp.model}, token in {u.input_tokens} / out {u.output_tokens})")
    return {"date": today, "generated": now_utc.isoformat(), "ringkasan": data["ringkasan"], "topik": topik}

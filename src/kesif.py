"""Keşif 5. tur: yeni kaynak adayları (Kariyer Kapısı, ÖSYM duyuruları, İŞKUR, Resmî Gazete).
Çıktı 'kesif/' klasörüne yazılır ve artifact olarak indirilir."""
import json
import pathlib
import re
import requests

CIKTI = pathlib.Path("kesif")
CIKTI.mkdir(exist_ok=True)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
H = {"User-Agent": UA, "Accept-Language": "tr-TR,tr;q=0.9"}
KK = "https://kariyerkapisi.gov.tr"

# düz istekle denenecekler
ISTEK = [
    KK + "/RSS", KK + "/RSS?t=Memur",
    "https://osym.gov.tr/Duyurular/Index",
    "https://www.iskur.gov.tr/",
    "https://www.resmigazete.gov.tr/",
]
# tarayıcıyla açılıp arka plan istekleri yakalanacaklar
TARAYICI = [
    KK + "/isealim",
    "https://osym.gov.tr/Duyurular/Index",
    "https://www.iskur.gov.tr/",
    "https://www.resmigazete.gov.tr/",
]


def ad(url):
    return re.sub(r"[^a-z0-9]+", "_", url.lower()).strip("_")[:60]


def al(url):
    try:
        r = requests.get(url, headers=H, timeout=30)
        (CIKTI / f"{ad(url)}__istek.txt").write_text(r.text[:200000], encoding="utf-8")
        linkler = sorted(set(re.findall(r'href="([^"#]+)"', r.text)))
        ilgili = [l for l in linkler if re.search(r"ilan|kamu|duyuru|kpss|memur|personel|alim|alım", l, re.I)][:80]
        return {"status": r.status_code, "uzunluk": len(r.text), "tip": r.headers.get("content-type"),
                "ilgili_linkler": ilgili}
    except Exception as e:
        return {"hata": str(e)[:300]}


def js_dosyalari():
    """Kariyer Kapısı'nın kendi JS dosyaları (API adresi burada yazıyor)."""
    out = {}
    try:
        html = requests.get(KK + "/isealim", headers=H, timeout=30).text
        for src in sorted(set(re.findall(r'src="(/js/[^"]+)"', html))):
            out[src] = al(KK + src)
    except Exception as e:
        out["hata"] = str(e)[:300]
    return out


def tarayici(url):
    from playwright.sync_api import sync_playwright
    kayit = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(user_agent=UA, locale="tr-TR")

        def yakala(resp):
            rq = resp.request
            if rq.resource_type not in ("xhr", "fetch") or any(x in resp.url for x in ("google", "doubleclick", "analytics")):
                return
            try:
                govde = resp.text()[:5000]
            except Exception:
                govde = ""
            kayit.append({"metod": rq.method, "url": resp.url, "status": resp.status,
                          "istek_govdesi": (rq.post_data or "")[:1200],
                          "tip": resp.headers.get("content-type", ""), "ornek": govde})

        pg.on("response", yakala)
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(12000)
            (CIKTI / f"{ad(url)}__render.html").write_text(pg.content()[:300000], encoding="utf-8")
            pg.screenshot(path=str(CIKTI / f"{ad(url)}.png"))
        except Exception as e:
            kayit.append({"hata": str(e)[:400]})
        b.close()
    return kayit


if __name__ == "__main__":
    rapor = {"istek": {u: al(u) for u in ISTEK}, "kk_js": js_dosyalari(), "xhr": {}}
    for u in TARAYICI:
        rapor["xhr"][u] = tarayici(u)
    (CIKTI / "rapor.json").write_text(json.dumps(rapor, ensure_ascii=False, indent=1), encoding="utf-8")
    print({u: v.get("status", v.get("hata")) for u, v in rapor["istek"].items()})
    print({u: len(v) for u, v in rapor["xhr"].items()})

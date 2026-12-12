"""Keşif 6. tur: Kariyer Kapısı ilan detayı + görseli, Kariyer Kapısı API erişimi, İŞKUR kamu ilan sayfaları."""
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
API = "https://api.kariyerkapisi.gov.tr/api"
ISKUR = ["https://www.iskur.gov.tr/ilanlar/kamu-memur-alim-ilanlari/",
         "https://www.iskur.gov.tr/ilanlar/kurumdisi-kamu-isci-alim-ilanlari/"]


def ad(url):
    return re.sub(r"[^a-z0-9]+", "_", url.lower()).strip("_")[:60]


def al(url, ad_=None, **kw):
    try:
        r = requests.get(url, headers=H, timeout=30, **kw)
        (CIKTI / f"{ad_ or ad(url)}__istek.txt").write_text(r.text[:200000], encoding="utf-8")
        return {"status": r.status_code, "uzunluk": len(r.text), "tip": r.headers.get("content-type")}
    except Exception as e:
        return {"hata": str(e)[:300]}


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
                          "istek_basliklari": {k: v[:60] for k, v in rq.headers.items() if k.lower() in ("authorization", "content-type", "origin", "x-requested-with")},
                          "ornek": govde})

        pg.on("response", yakala)
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(12000)
            (CIKTI / f"{ad(url)}__render.html").write_text(pg.content()[:300000], encoding="utf-8")
            pg.screenshot(path=str(CIKTI / f"{ad(url)}.png"), full_page=True)
        except Exception as e:
            kayit.append({"hata": str(e)[:400]})
        b.close()
    return kayit


if __name__ == "__main__":
    rapor = {"istek": {}, "xhr": {}, "gorseller": {}}
    rss = requests.get(KK + "/RSS", headers=H, timeout=30).text
    ilanlar = re.findall(r"<link>(https://kariyerkapisi\.gov\.tr/IlanDetay\?i=[^<]+)</link>.*?<enclosure url=\"([^\"]+)\"", rss, re.S)
    # 1) ilan görselleri (ilk 4) ve detay sayfaları
    for n, (link, gorsel) in enumerate(ilanlar[:4]):
        try:
            r = requests.get(gorsel, headers=H, timeout=30)
            (CIKTI / f"ilan_gorsel_{n}.png").write_bytes(r.content)
            rapor["gorseller"][link] = {"gorsel": gorsel, "status": r.status_code, "bayt": len(r.content)}
        except Exception as e:
            rapor["gorseller"][link] = {"hata": str(e)[:200]}
        rapor["istek"][link] = al(link, f"ilan_detay_{n}")
    # 2) Kariyer Kapısı API'si Actions'tan erişilebilir mi?
    for yol in ("/ilan/GetIlanTuruList", "/ilan/GetIlanCountForKurumPublic"):
        rapor["istek"][API + yol] = al(API + yol, ad(yol))
    # 3) İŞKUR kamu ilan sayfaları
    for u in ISKUR:
        rapor["istek"][u] = al(u)
    # 4) tarayıcıyla: bir ilan detayı + İŞKUR sayfaları
    hedefler = ([ilanlar[0][0]] if ilanlar else []) + ISKUR
    for u in hedefler:
        rapor["xhr"][u] = tarayici(u)
    (CIKTI / "rapor.json").write_text(json.dumps(rapor, ensure_ascii=False, indent=1), encoding="utf-8")
    print({u: v.get("status", v.get("hata")) for u, v in rapor["istek"].items()})
    print({u: len(v) for u, v in rapor["xhr"].items()})

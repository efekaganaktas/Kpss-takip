"""Keşif 2. tur: ilan.gov.tr Kamu-Akademik Personel kategorisi + Kariyer Kapısı RSS."""
import json
import pathlib
import re
import requests

CIKTI = pathlib.Path("kesif")
CIKTI.mkdir(exist_ok=True)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
SADECE_ISTEK = ["https://kariyerkapisi.gov.tr/RSS/RssLinkiAl"]
TARAYICI = [
    "https://www.ilan.gov.tr/ilan/kategori/8/kamu-akademik-personel",
    "https://www.ilan.gov.tr/ilan/2307838/kamu-akademik-personel-kamu-personel-alim-ve-sinavlari-bireysel-danismanlik-hizmeti-alim-ilani",
]
GURULTU = ("doubleclick", "adtrafficquality", "analitik.bik", "Banner/GetDetail", "medya.ilan", "AbpUserConfiguration")


def ad(url):
    return re.sub(r"[^a-z0-9]+", "_", url.lower()).strip("_")[:70]


def istek(url):
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
        (CIKTI / f"{ad(url)}__requests.txt").write_text(r.text[:200000], encoding="utf-8")
        return {"status": r.status_code, "uzunluk": len(r.text), "tip": r.headers.get("content-type")}
    except Exception as e:
        return {"hata": str(e)}


def tarayici(url):
    from playwright.sync_api import sync_playwright
    xhr = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(user_agent=UA, locale="tr-TR")

        def yakala(resp):
            if any(g in resp.url for g in GURULTU):
                return
            tip = resp.headers.get("content-type", "")
            if "json" in tip or "xml" in tip:
                try:
                    govde = resp.text()[:8000]
                except Exception:
                    govde = ""
                rq = resp.request
                xhr.append({"metod": rq.method, "istek_govdesi": (rq.post_data or "")[:2000],
                            "url": resp.url, "status": resp.status, "ornek": govde})

        pg.on("response", yakala)
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(10000)
            (CIKTI / f"{ad(url)}__render.html").write_text(pg.content()[:400000], encoding="utf-8")
            pg.screenshot(path=str(CIKTI / f"{ad(url)}.png"))
        except Exception as e:
            xhr.append({"hata": str(e)[:500]})
        b.close()
    return xhr


if __name__ == "__main__":
    rapor = {}
    for u in SADECE_ISTEK:
        rapor[u] = {"requests": istek(u)}
    for u in TARAYICI:
        rapor[u] = {"xhr": tarayici(u)}
    (CIKTI / "rapor.json").write_text(json.dumps(rapor, ensure_ascii=False, indent=1), encoding="utf-8")
    print({u: v.get("requests") or len(v.get("xhr", [])) for u, v in rapor.items()})

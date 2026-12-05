"""Sitelerin gerçek yapısını çıkarır: ham HTML, tarayıcıyla işlenmiş HTML ve
arka planda çağrılan JSON/API adresleri. Çıktı 'kesif/' klasörüne yazılır."""
import json
import pathlib
import re
import requests

HEDEFLER = [
    "https://kamuilan.sbb.gov.tr/",
    "https://www.ilan.gov.tr/",
    "https://kariyerkapisi.gov.tr/isealim",
]
CIKTI = pathlib.Path("kesif")
CIKTI.mkdir(exist_ok=True)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")


def ad(url):
    return re.sub(r"[^a-z0-9]+", "_", url.lower()).strip("_")[:60]


def ham(url):
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=30)
        (CIKTI / f"{ad(url)}__requests.html").write_text(r.text, encoding="utf-8")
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
            tip = resp.headers.get("content-type", "")
            if "json" in tip or "xml" in tip:
                try:
                    govde = resp.text()[:3000]
                except Exception:
                    govde = ""
                xhr.append({"url": resp.url, "status": resp.status, "tip": tip, "ornek": govde})

        pg.on("response", yakala)
        try:
            pg.goto(url, wait_until="networkidle", timeout=60000)
            pg.wait_for_timeout(3000)
            (CIKTI / f"{ad(url)}__render.html").write_text(pg.content(), encoding="utf-8")
            pg.screenshot(path=str(CIKTI / f"{ad(url)}.png"), full_page=False)
        except Exception as e:
            xhr.append({"hata": str(e)})
        b.close()
    return xhr


if __name__ == "__main__":
    rapor = {}
    for u in HEDEFLER:
        rapor[u] = {"requests": ham(u), "xhr": tarayici(u)}
    (CIKTI / "rapor.json").write_text(json.dumps(rapor, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({u: v["requests"] for u, v in rapor.items()}, ensure_ascii=False, indent=1))

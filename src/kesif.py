"""Keşif 4. tur: Kariyer Kapısı aktif ilan listesinin arka plan API'si."""
import json
import pathlib
import re
import requests

CIKTI = pathlib.Path("kesif")
CIKTI.mkdir(exist_ok=True)
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
SITE = "https://kariyerkapisi.gov.tr"
H = {"User-Agent": UA}


def ad(url):
    return re.sub(r"[^a-z0-9]+", "_", url.lower()).strip("_")[:70]


def al(url):
    try:
        r = requests.get(url, headers=H, timeout=30)
        (CIKTI / f"{ad(url)}.txt").write_text(r.text[:150000], encoding="utf-8")
        return {"status": r.status_code, "uzunluk": len(r.text), "tip": r.headers.get("content-type")}
    except Exception as e:
        return {"hata": str(e)}


def tarayici(url):
    from playwright.sync_api import sync_playwright
    kayit = []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(user_agent=UA, locale="tr-TR")

        def yakala(resp):
            rq = resp.request
            if rq.resource_type not in ("xhr", "fetch") or "google" in resp.url:
                return
            try:
                govde = resp.text()[:6000]
            except Exception:
                govde = ""
            kayit.append({"metod": rq.method, "url": resp.url, "status": resp.status,
                          "istek_govdesi": (rq.post_data or "")[:1500],
                          "tip": resp.headers.get("content-type", ""), "ornek": govde})

        pg.on("response", yakala)
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=60000)
            pg.wait_for_timeout(15000)
            (CIKTI / "isealim_render.html").write_text(pg.content()[:300000], encoding="utf-8")
            pg.screenshot(path=str(CIKTI / "isealim.png"))
        except Exception as e:
            kayit.append({"hata": str(e)[:500]})
        b.close()
    return kayit


if __name__ == "__main__":
    rapor = {"istekler": {}}
    # 1) RSS adresi denemeleri
    for u in [SITE + "/RSS", SITE + "/RSS?t=Memur", SITE + "/RSS/"]:
        rapor["istekler"][u] = al(u)
    # 2) isealim sayfasının kendi JS dosyaları (apiURL burada)
    html = requests.get(SITE + "/isealim", headers=H, timeout=30).text
    for src in sorted(set(re.findall(r'src="(/js/[^"]+)"', html))):
        rapor["istekler"][SITE + src] = al(SITE + src)
    # 3) tarayıcıyla arka plan istekleri
    rapor["xhr"] = tarayici(SITE + "/isealim")
    (CIKTI / "rapor.json").write_text(json.dumps(rapor, ensure_ascii=False, indent=1), encoding="utf-8")
    print({k: v.get("status", v.get("hata")) for k, v in rapor["istekler"].items()}, len(rapor["xhr"]))

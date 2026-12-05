"""İlan metninden şartları okur ve profille karşılaştırır.
Kural: sadece yüksek güvenle 'karşılanmıyor' dediklerimiz ❌ olur; emin olamadığımız her şey ⚠️ kalır."""
import datetime as dt
import re

from .config import tr_lower

GECERLI_TURLER = set(range(1, 31)) | {93, 94}
AYLAR = {"ocak": 1, "şubat": 2, "mart": 3, "nisan": 4, "mayıs": 5, "haziran": 6, "temmuz": 7,
         "ağustos": 8, "eylül": 9, "ekim": 10, "kasım": 11, "aralık": 12}
KANALLAR = [
    ("kariyerkapisi", "Kariyer Kapısı (e-Devlet)"), ("kariyer kapısı", "Kariyer Kapısı (e-Devlet)"),
    ("ais.osym", "ÖSYM AİS"), ("iskur", "İŞKUR"), ("e-posta", "E-posta"), ("elden", "Elden başvuru"),
    ("posta", "Posta"), ("e-devlet", "e-Devlet"),
]
ONLISANS = ["ön lisans", "önlisans", "meslek yüksekokul", "iki yıllık", "2 yıllık"]
LISE = ["lise", "ortaöğretim", "ortaokul", "ilköğretim"]


# ---------- tarih ve kanal ----------
def _tarihler(parca: str) -> list[dt.date]:
    out = []
    for g, a, y in re.findall(r"(?<!\d)(\d{1,2})\s*[./]\s*(\d{1,2})\s*[./]\s*(20\d{2})", parca):
        try:
            out.append(dt.date(int(y), int(a), int(g)))
        except ValueError:
            pass
    for g, ay, y in re.findall(r"(?<!\d)(\d{1,2})\s+(ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)\s+(20\d{2})", parca):
        try:
            out.append(dt.date(int(y), AYLAR[ay], int(g)))
        except ValueError:
            pass
    return out


def son_basvuru_bul(metin: str, yayin_tarihi: str = "") -> str:
    """'başvuru' kelimesinin yakınındaki tarihlerden mantıklı olan en geç tarihi döndürür (ISO)."""
    t = tr_lower(metin)
    try:
        yayin = dt.date.fromisoformat(yayin_tarihi)
    except ValueError:
        yayin = dt.date.today()
    alt, ust = yayin - dt.timedelta(days=2), yayin + dt.timedelta(days=120)
    adaylar = []
    for m in re.finditer(r"başvuru", t):
        adaylar += _tarihler(t[m.start(): m.start() + 300])
    adaylar = [d for d in adaylar if alt <= d <= ust]
    return max(adaylar).isoformat() if adaylar else ""


def kanal_bul(metin: str) -> str:
    t = tr_lower(metin)
    pencere = " ".join(t[m.start(): m.start() + 300] for m in re.finditer(r"başvuru", t))
    for anahtar, ad in KANALLAR:
        if anahtar in pencere:
            return ad
    for anahtar, ad in KANALLAR[:4]:
        if anahtar in t:
            return ad
    return "İlan metnine bak"


# ---------- şart analizi ----------
def _puan_turleri(t: str) -> dict:
    bulunan = {}
    for m in re.finditer(r"kpss\s*[-–]?\s*p\s?(\d{1,3})(?!\d)|(?<![a-z0-9çğıöşü])p(\d{1,3})(?!\d)", t):
        n = int(m.group(1) or m.group(2))
        if n in GECERLI_TURLER:
            bulunan.setdefault(n, []).append(m.end())
    return bulunan


def _taban_puanlar(t: str, bitisler: list[int]) -> list[float]:
    out = []
    for e in bitisler:
        m = re.search(r"(?<![\d.,])(\d{2,3}(?:[.,]\d{1,3})?)(?![\d])", t[e:e + 45])
        if m:
            v = float(m.group(1).replace(",", "."))
            if 40 <= v <= 100:
                out.append(v)
    return out


def analiz(metin: str, profil: dict) -> dict:
    t = tr_lower(metin)
    k, c, r = [], [], []           # karşılanan, kontrol, karşılanmayan
    kpss = profil.get("kpss", {})
    tur = int(re.sub(r"\D", "", str(kpss.get("tur", "93"))) or 93)
    puan = float(kpss.get("puan", 0))
    yas = int(profil.get("yas", 0) or 0)
    ehliyetler = {str(x).lower() for x in profil.get("ehliyet", [])}
    onlisans_var = False
    puan_ok = False

    # --- öğrenim düzeyi ---
    onlisans_var = any(x in t for x in ONLISANS)
    t_lisanssiz = t
    for x in ONLISANS + ["yüksek lisans", "yükseklisans"]:
        t_lisanssiz = t_lisanssiz.replace(x, " ")
    lisans_var = "lisans" in t_lisanssiz or "fakülte" in t_lisanssiz
    lise_var = any(x in t for x in LISE)
    if onlisans_var:
        k.append("Ön lisans düzeyi ilanda geçiyor")
    elif lisans_var and not lise_var:
        r.append("Sadece lisans ve üzeri öğrenim isteniyor")
    elif lise_var:
        c.append("Lise düzeyi kadro görünüyor, ön lisans mezununun başvurup başvuramayacağını kontrol et")

    # --- KPSS puan türü ve taban puan ---
    turler = _puan_turleri(t)
    if turler:
        if tur in turler:
            tabanlar = _taban_puanlar(t, turler[tur])
            if tabanlar:
                en_dusuk = min(tabanlar)
                if en_dusuk <= puan:
                    k.append(f"KPSS P{tur}, taban puan {en_dusuk:g} (sende {puan:g})")
                    puan_ok = True
                else:
                    r.append(f"KPSS P{tur} taban puanı {en_dusuk:g} > senin puanın {puan:g}")
            else:
                k.append(f"KPSS P{tur} aranıyor")
                c.append("Taban puanı okunamadı, ilandan kontrol et")
        else:
            r.append("İstenen KPSS puan türü: " + ", ".join(f"P{n}" for n in sorted(turler)) + f" (sende P{tur})")
    else:
        c.append("KPSS puan türü / taban puan ilandan okunamadı")

    # --- yaş ---
    maks = [int(x) for x in re.findall(r"(\d{2})\s*yaş\w*\s*(?:gün\w*\s*)?(?:doldurmamış|aşmamış|geçirmemiş|bitirmemiş|almamış)", t)]
    maks += [int(x) for x in re.findall(r"en\s+fazla\s+(\d{2})\s*yaş", t)]
    asgari = [int(x) for x in re.findall(r"(\d{2})\s*yaş\w*\s*(?:gün\w*\s*)?(?:doldurmuş|tamamlamış|bitirmiş)", t)]
    if maks and yas:
        if max(maks) < yas:
            r.append(f"Yaş sınırı {max(maks)}, sen {yas} yaşındasın")
        else:
            k.append(f"Yaş sınırı ({max(maks)}) uygun")
    if asgari and yas and min(asgari) > yas:
        r.append(f"En az {min(asgari)} yaş isteniyor (sen {yas})")

    # --- askerlik ---
    if re.search(r"askerlik|askerli", t):
        if re.search(r"tecil\w*[^.]{0,60}(başvuramaz|kabul edilmez|değerlendirilmez)", t):
            r.append("Tecilli adaylar başvuramıyor")
        elif re.search(r"tecil|ertelen|erteleme", t):
            k.append("Askerlik: tecilli/ertelenmiş durumu için hüküm var")
        else:
            c.append("Askerlik şartı var, tecilli olman uygun mu ilandan teyit et")

    # --- cinsiyet / boy ---
    if re.search(r"(sadece|yalnızca)\s+(kadın|bayan)", t) and str(profil.get("cinsiyet", "")).lower().startswith("e"):
        r.append("Yalnızca kadın adaylar")
    if re.search(r"(?<![a-zçğıöşü])boy(?![a-zçğıöşü])", t):
        c.append("Boy şartı geçiyor")

    # --- ehliyet ---
    harfler = set(re.findall(r"(?<![a-zçğıöşü0-9])([a-g])\s*sınıf", t))
    for a, b in re.findall(r"(?<![a-zçğıöşü0-9])([a-g])\s*(?:ve|veya|,|/)\s*([a-g])\s*sınıf", t):
        harfler |= {a, b}
    if harfler and re.search(r"sürücü|ehliyet", t):
        if harfler & ehliyetler:
            k.append("Sürücü belgesi şartı karşılanıyor")
        else:
            r.append("Sürücü belgesi: " + "/".join(x.upper() for x in sorted(harfler)) + " sınıfı isteniyor")

    # --- bölüm ---
    if "bilgisayar programcılığı" in t:
        k.append("Bilgisayar Programcılığı bölümü ilanda geçiyor")
    elif onlisans_var:
        if re.search(r"herhangi bir (bölüm|program)|bölüm şartı aranmaz|bölüm ayrımı", t):
            k.append("Bölüm şartı yok")
        else:
            c.append("Ön lisans bölüm şartını kontrol et (Bilgisayar Programcılığı bulunamadı)")

    return {"karsilanan": k, "kontrol": c, "karsilanmayan": r,
            "pozitif": puan_ok and onlisans_var}

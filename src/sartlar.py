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


# ---------- şart analizi (kadro bazlı) ----------
MARK = re.compile(r"kpss\s*[-–]?\s*\(?\s*p\s?(\d{1,3})(?!\d)|(?<![a-z0-9çğıöşü])p(\d{1,3})(?!\d)")
SAYI_KELIME = {"elli": 50, "elli beş": 55, "altmış": 60, "altmış beş": 65, "yetmiş": 70,
               "yetmiş beş": 75, "seksen": 80, "seksen beş": 85, "doksan": 90}

DENEYIM = [
    r"(deneyim|tecrübe)\s*(belgesi|sahibi|şartı)", r"(deneyimli|tecrübeli)", r"iş deneyim",
    r"en az\s+(?:\w+\s+){0,2}(?:\(\d+\)\s*)?(?:yıl|sene)\w*\s+(?:\w+\s+){0,10}?(?:çalış|deneyim|tecrübe|görev yap|hizmet|staj)",
    r"(çalışmış|görev yapmış|hizmet vermiş)\s+olmak",
]
SERTIFIKA = [
    r"sertifika", r"(ustalık|kalfalık|mesleki yeterlilik|yeterlilik)\s+belge", r"\bmyk\b",
    r"pedagojik formasyon", r"tescilli|tescil\s+belge", r"ruhsat", r"yabancı dil belgesi|\byds\b|\byökdil\b|\bkpds\b",
    r"belgelendirmek şartıyla",
]
TERCIH = re.compile(r"tercih|avantaj|öncelik")
# Resmî ilan tabloları: kod, unvan, adet, öğrenim, KPSS türü, şartlar.
KODLU_KADRO = re.compile(
    r"\b(20\d{2}[a-zçğıöşü]{2,10}\d{2,6})\s+([^\n|]{3,100}?)\s+\d{1,4}\s+"
    r"(ön\s*lisans|lisans|ortaöğretim|lise)\s+(?:kpss\s*)?p\s*(\d{1,3})\b"
)



def _sayi(m_str: str) -> float | None:
    try:
        v = float(m_str.replace(",", "."))
    except ValueError:
        return None
    return v if 40 <= v <= 100 else None


def _isaretler(t: str) -> list:
    out = []
    for m in MARK.finditer(t):
        n = int(m.group(1) or m.group(2))
        if n in GECERLI_TURLER:
            out.append((m.start(), m.end(), n))
    return out


def _anma_mi(t: str, ms: list, i: int) -> bool:
    """P93 bir kadro satırı mı, yoksa 'ön lisans mezunları için P93 esas alınır' gibi bir genel cümle mi?"""
    s, e, _ = ms[i]
    w = t[max(0, s - 120): e + 120]
    turler = {int(x or y) for x, y in MARK.findall(w)}
    return len(turler) >= 2 or bool(re.search(r"esas alın|mezunları için|mezunlar için|puan türü esas|puan türünden en yüksek|öncelik tanın|eşit puan|puanı eşit|puanının eşit|sıralama yapılırken|sözlü sınav", w))


def _taban_hemen(t: str, e: int, sinir: int):
    """Puan türünün hemen ardından gelen taban puan: 'P93 70', 'P93 En az 60 puan', 'puan türünden 50 ve üzeri'."""
    m = re.match(r"\s*\)?\s*(?:puan türünden|puan türü|puanından|puanı)?\s*(?:en az\s*|asgari\s*)?(?:\()?(\d{2,3}(?:[.,]\d{1,3})?)(?!\d|[.,]\d)", t[e:min(sinir, e + 80)])
    return _sayi(m.group(1)) if m else None


def _taban_genel(t: str):
    """Metinde 'en az 60 puan', 'asgari 70 (yetmiş)', 'en az altmış (60) puan' gibi ifadelerden en küçük taban."""
    aday = []
    for m in re.finditer(r"(?:en az|asgari|taban puan\w*)\s*(?:[^\d.]{0,40}?)(?:\()?(\d{2,3}(?:[.,]\d{1,3})?)(?!\d|[.,]\d)", t):
        v = _sayi(m.group(1))
        sonra = t[m.end():m.end() + 45]
        if v and (re.match(r"\s*\)?\s*(?:\([a-zçğıöşü\s]+\)\s*)?(?:kpss\s+)?puan\b", sonra)
                  or (re.match(r"\s*\)?\s*(?:\([a-zçğıöşü\s]+\)\s*)?ve\s+(?:üzeri|daha|yukarı)", sonra)
                      and re.search(r"kpss|puan|\bp\d{1,3}\b", t[max(0, m.start()-70):m.start()]))
                  or re.search(r"taban puan", m.group(0))):
            aday.append(v)
    for kelime, v in SAYI_KELIME.items():
        if re.search(rf"(?:en az|asgari)\s+{kelime}\s*(?:\(\d+\))?\s*(?:puan|ve üzer)", t):
            aday.append(float(v))
    return min(aday) if aday else None


def _blok_bol(t: str, orig: str, specs: list, tur: int):
    """Kadro satırlarını (puan türü işaretleri) bloklara ayırır.
    Dönen: [(bas, son, isaret_bas, isaret_son, duzen, sonraki_bas, baslik_metni)] sadece 'tur' için."""
    onde = sonra = 0
    for s_, e_, _ in specs:
        once, sonr = "mezun" in t[max(0, s_ - 200):s_], "mezun" in t[e_:e_ + 250]
        if once and not sonr:
            onde += 1
        elif sonr and not once:
            sonra += 1
    duzen = "sonra" if sonra > onde else "once"
    bitis = re.compile(r"(?:olmak|olmamak|bulunmamak|almak|etmek|yapmak|ibraz etmek)\s*[.,;]")
    bloklar, onceki_kesim = [], None
    for i, (s_, e_, n) in enumerate(specs):
        sonraki_bas = specs[i + 1][0] if i + 1 < len(specs) else min(len(t), e_ + 1500)
        if duzen == "sonra":
            seg = t[s_:sonraki_bas]
            ms_ = list(bitis.finditer(seg))
            kesim = s_ + ms_[-1].end() if ms_ and i + 1 < len(specs) else max(e_, sonraki_bas - 45 if i + 1 < len(specs) else sonraki_bas)
            baslik = orig[(onceki_kesim if onceki_kesim is not None else max(0, s_ - 100)):s_]
            blok = (s_, kesim, s_, e_, duzen, sonraki_bas, baslik)
            onceki_kesim = kesim
        else:
            onceki_bitis = specs[i - 1][1] if i > 0 else max(0, s_ - 1200)
            blok = (onceki_bitis, min(e_ + 80, sonraki_bas), s_, e_, duzen, sonraki_bas, "")
        if n == tur:
            bloklar.append(blok)
    return bloklar


def _baslik_temizle(h: str) -> str:
    h = re.sub(r"\b(ön\s?lisans|önlisans|lisans|ortaöğretim|kpss|20\d\d)\b", " ", h, flags=re.I)
    h = re.sub(r"[\d\s]+$", "", re.sub(r"\s+", " ", h)).strip(" -:.")
    return h[-70:].strip()


def _kadro_adi(orig: str, baslik: str = "") -> str:
    kalip = [
        r"(?:^|\s)\d{1,3}\s+([A-ZÇĞİÖŞÜ][^\d|]{2,50}?)\s+(?:GİH|TH|SH|AH|EH|DH|YH|İH|MİH)\s*\d",
        r"([A-ZÇĞİÖŞÜ][a-zçğıöşü]+(?: [A-ZÇĞİÖŞÜ][a-zçğıöşü]+){0,3})\s*\(\s*(?:Erkek|Kadın)",
        r"\b[A-ZÇĞİÖŞÜ0-9.\-]{2,10}\s+([A-ZÇĞİÖŞÜ][a-zçğıöşü][^\d]{2,40}?)\s+(?:20\d\d\s+)?KPSS",
    ]
    for k_ in kalip:
        m = re.search(k_, orig)
        if m:
            ad = m.group(1).strip()
            if 3 <= len(ad) <= 45 and not re.search(r"kpss|sınav|yılı", ad, re.I):
                return ad
    h = _baslik_temizle(baslik)
    return h if 3 <= len(h) <= 60 and not re.search(r"kpss|sınav|yılı|puan", h, re.I) else ""


def _bolum(bt: str, onlisans: bool):
    """-> ('bizim'|'genel'|'benzer'|'liste'|'bilinmiyor')"""
    if "bilgisayar programcılığı" in bt:
        return "bizim"
    if re.search(r"herhangi bir\s+(ön\s?lisans|önlisans|bölüm|program|yükseköğretim)|(bölüm|program)\s+(şartı|ayrımı)\s+(aranmaz|yoktur)|(ön\s?lisans|önlisans)\s+(mezunu|mezunları)\s+olmak", bt):
        return "genel"
    if onlisans and re.search(r"program(?:larından|ından) birinden mezun|programından mezun|bölümlerinden birinden mezun", bt):
        return "liste"
    if re.search(r"bilgisayar|bilişim", bt):
        return "benzer"
    if onlisans:
        return "liste"
    return "bilinmiyor"


def _blok_degerlendir(orig: str, bt: str, onceki_pencere: str, taban, profil: dict, puan: float, ehliyetler: set,
                      genis: bool = False, baslik: str = "", kadro_kodu: str = ""):
    k, c, r = [], [], []
    # taban puan
    if taban is None:
        c.append("Taban puan okunamadı")
    elif taban > puan:
        r.append(f"Taban puan {taban:g} > senin puanın {puan:g}")
    else:
        k.append(f"Taban puan {taban:g} (sende {puan:g})")

    # Bölüm adı tercihlerde veya komşu satırda geçiyorsa mezuniyet şartı sayılmaz.
    zorunlu, _, tercihler = bt.partition("tercih sebebi:")
    b = _bolum(zorunlu, any(x in zorunlu for x in ONLISANS))
    if kadro_kodu and b == "benzer" and re.search(r"programından birinden mezun|programlarından birinden mezun", zorunlu):
        b = "liste"
    if b == "bizim":
        k.append("Bilgisayar Programcılığı bölümü kadroda geçiyor")
    elif b == "genel":
        k.append("Ön lisans, bölüm kısıtı yok görünüyor")
    elif b == "benzer":
        c.append("Bilgisayar/bilişim programları geçiyor, bölümünün kabul edilip edilmediğini kontrol et")
    elif b == "liste" and genis:
        c.append("Ön lisans bölüm şartını kontrol et (Bilgisayar Programcılığı bulunamadı)")
    elif b == "liste":
        r.append("Kadronun bölüm listesinde Bilgisayar Programcılığı yok")
    else:
        c.append("Bölüm şartı okunamadı")

    # cinsiyet
    son25 = onceki_pencere[-25:].strip()
    if (re.search(r"\(\s*kadın\s*\)", onceki_pencere[-80:]) or
            (re.search(r"kadın$", son25) and not re.search(r"(erkek\s*/\s*kadın|kadın\s*/\s*erkek)$", son25)) or
            re.search(r"(sadece|yalnızca)\s+(kadın|bayan)", bt)) and str(profil.get("cinsiyet", "")).lower().startswith("e"):
        r.append("Yalnızca kadın adaylar")

    # deneyim / sertifika / belge (sende yok)
    def tara(kaliplar, ad, mevcut):
        for kalip in kaliplar:
            for m in re.finditer(kalip, zorunlu):
                madde = re.split(r";|\n|(?<!\d)\.\s|(?<!\w)[a-zçğıöşü]\)\s", zorunlu[:m.start()])[-1]
                parca = zorunlu[m.start():m.end()+95].split(";")[0]
                aciklama = (madde.rsplit(" - ", 1)[-1].strip() + " " + parca).strip()
                if re.search(r"tercihen|tercih sebebi|avantaj", madde + parca):
                    continue
                kesin = re.search(r"sahibi olmak|sahip olmak|belgelemek|zorunlu|şarttır|gerekmektedir|ibraz", parca)
                if kesin and mevcut == [] and not genis:
                    r.append(f"{ad} zorunlu ({aciklama[:110]})")
                    return
                if kesin or ad == "Çalışma deneyimi":
                    c.append(f"{ad} şartını kontrol et ({parca[:70]})")
                    return
    tara(SERTIFIKA, "Sertifika/belge", profil.get("sertifikalar"))
    guvenlik = re.search(
        r"özel güvenlik(?: görevlisi)?(?: kimlik)? kart\w*[^.;]{0,55}(?:sahip olmak|bulunması|zorunlu)", zorunlu)
    if guvenlik and not genis and not re.search(r"tercihen|tercih sebebi|avantaj", zorunlu[max(0, guvenlik.start()-35):guvenlik.start()]):
        belgeler = profil.get("sertifikalar")
        if belgeler == []:
            r.append("Geçerli özel güvenlik görevlisi kartı zorunlu")
        else:
            c.append("Özel güvenlik görevlisi kartının türünü ve geçerliliğini kontrol et")
    sure = profil.get("deneyim_yil")
    if sure is None or float(sure) == 0:
        tara(DENEYIM, "Çalışma deneyimi", [] if sure is not None else None)

    # ehliyet
    harfler = set(re.findall(r"(?<![a-zçğıöşü0-9])([a-g])\)?\s*sınıf", zorunlu))
    for a, b2 in re.findall(r"(?<![a-zçğıöşü0-9])([a-g])\)?\s*(?:ve|veya|,|/)\s*\(?([a-g])\)?\s*sınıf", zorunlu):
        harfler |= {a, b2}
    if tercihler and re.search(r"ehliyet|sürücü belgesi", tercihler):
        k.append("Ehliyet tercih sebebi; zorunlu şart değil")
    if harfler and re.search(r"sürücü|ehliyet", zorunlu):
        if harfler & ehliyetler:
            k.append("Sürücü belgesi şartı karşılanıyor")
            if re.search(r"\d+\s*yıl\w*\s+(?:\w+\s+){0,3}sahip", zorunlu):
                c.append("Sürücü belgesine kaç yıldır sahip olman gerektiği şartı var, kontrol et")
        elif genis:
            c.append("Bazı pozisyonlarda " + "/".join(x.upper() for x in sorted(harfler)) + " sınıfı sürücü belgesi isteniyor")
        else:
            r.append("Sürücü belgesi: " + "/".join(x.upper() for x in sorted(harfler)) + " sınıfı isteniyor")

    # öğrenci
    if re.search(r"(örgün|aktif)[^.]{0,80}öğrenci[^.]{0,60}(bulunmamak|olmamak)", bt) and not profil.get("mezun"):
        c.append("Örgün öğrenci kaydı olmamalı, mezun olduğunu teyit et")

    ad = f"{baslik.strip()} ({kadro_kodu})" if kadro_kodu else _kadro_adi(orig, baslik)
    return {"k": k, "c": c, "r": r, "ad": ad, "taban": taban, "bolum": b,
            "ok": not r and not c and taban is not None and b in ("bizim", "genel")}


def analiz(metin: str, profil: dict, genel_baslik: bool = False, *, puan_yok: bool = False) -> dict:
    t = tr_lower(metin)
    k, c, r = [], [], []           # karşılanan, kontrol, karşılanmayan
    kpss = profil.get("kpss", {})
    tur = int(re.sub(r"\D", "", str(kpss.get("tur", "93"))) or 93)
    puan = float(str(kpss.get("puan", 0)).replace(",", "."))
    yas = int(profil.get("yas", 0) or 0)
    ehliyetler = {str(x).lower() for x in profil.get("ehliyet", [])}

    lisans = re.search(r"(?:dört|4)\s+yıllık.{0,1100}?(?:mezun olmak|mezunu olmak)", t, re.S)
    onlisans = re.search(r"ön\s*lisans|meslek yüksekokul|(?:iki|2) yıllık", t)
    if str(profil.get("ogrenim", "")).lower() in ("onlisans", "önlisans", "ön lisans") and lisans and not onlisans:
        return {"karsilanan": [], "kontrol": [], "karsilanmayan": ["İlan dört yıllık mezuniyet istiyor"], "pozitif": False}

    # --- ilan geneli: yaş, askerlik ---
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
    if re.search(r"askerlik\w*[^.]{0,80}(ilişiği|ilgisi|yapmış|muaf|bulunmamak|olmak|olmamak|tecil|ertele)|(yapmış|muaf)[^.]{0,40}askerlik", t):
        if re.search(r"tecil\w*[^.]{0,60}(başvuramaz|kabul edilmez|değerlendirilmez)", t):
            r.append("Tecilli adaylar başvuramıyor")
        elif re.search(r"tecil|ertelen|erteleme", t):
            k.append("Askerlik: tecilli/ertelenmiş durumu için hüküm var")
        else:
            c.append("Askerlik şartı var, tecilli olman uygun mu ilandan teyit et")
    for yil in re.findall(r"(?<!\d)((?:19|20)\d{2})\s*(?:yılı\s*)?(?:ve\s+(?:sonra|sonrası)|ve\s+daha\s+sonra)\s*doğumlu", t):
        sinir, bugun_yil = int(yil), dt.date.today().year
        if yas:
            if bugun_yil - yas - 1 >= sinir:
                k.append(f"Doğum yılı şartı ({sinir} ve sonrası) uygun")
            elif bugun_yil - yas >= sinir:
                c.append(f"Doğum yılı şartı {sinir} ve sonrası, doğum gününe göre sınırda, kontrol et")
            else:
                r.append(f"{sinir} ve sonrası doğumlu olmak gerekiyor")
        break
    if re.search(r"(?<![a-zçğıöşü])boy(?![a-zçğıöşü])", t):
        c.append("Boy şartı geçiyor")

    # --- kadro bazlı analiz ---
    ms = _isaretler(t)
    specs = [x for i, x in enumerate(ms) if not _anma_mi(t, ms, i)]
    bizim_spec = [x for x in specs if x[2] == tur]
    sonuclar = []

    satirlar = list(re.finditer(r"kpssp(\d{1,3})\s+([^;]{1,170}?)\s+\(kod\.?\s*([0-9]+[a-zçğıöşü])\)", t))
    kodlu_satirlar = list(KODLU_KADRO.finditer(t))
    if puan_yok and not ms:
        b = _blok_degerlendir(metin, t, "", None, profil, puan, ehliyetler, genis=genel_baslik)
        b["c"].remove("Taban puan okunamadı")
        b["k"].append("Resmî ilanda KPSS şartı aranmıyor")
        b["ok"] = not b["c"] and not b["r"] and b["bolum"] in ("bizim", "genel")
        sonuclar.append(b)
    elif kodlu_satirlar:
        # Aynı P93 türünün şart metninde tekrar geçmesi yeni kadro anlamına gelmez.
        for idx, m in enumerate(kodlu_satirlar):
            if int(m.group(4)) != tur:
                continue
            if tur == 93 and not m.group(3).startswith("ön"):
                continue
            son = kodlu_satirlar[idx+1].start() if idx+1 < len(kodlu_satirlar) else len(t)
            ham = metin[m.end():son]
            ham = re.split(r"\bGENEL\s*(?:/\s*ÖZEL\s*)?(?:KOŞULLAR|ŞARTLAR)\b", ham, maxsplit=1, flags=re.I)[0]
            bt = tr_lower(ham)
            sonuclar.append(_blok_degerlendir(ham, bt, "", _taban_genel(bt.partition("tercih sebebi:")[0]),
                                              profil, puan, ehliyetler, baslik=metin[m.start(2):m.end(2)],
                                              kadro_kodu=metin[m.start(1):m.end(1)]))
        if not sonuclar:
            r.append(f"İlan tablosunda P{tur} ve öğrenim düzeyine uyan kadro yok")
    elif satirlar:
        # TPAO tablosu: KPSS türü, unvan, kadro kodu ve şartlar aynı satırda.
        for idx, m in enumerate(satirlar):
            if int(m.group(1)) != tur:
                continue
            son = satirlar[idx+1].start() if idx+1 < len(satirlar) else len(t)
            ham = metin[m.end():son]
            ham = re.split(r"\s+\d{1,2}\s+KAMU\s|ALIMLARDA UYGULANACAK USUL", ham, maxsplit=1, flags=re.I)[0]
            bt = tr_lower(ham)
            sonuclar.append(_blok_degerlendir(ham, bt, "", _taban_genel(bt.split("tercih sebebi:")[0]),
                                              profil, puan, ehliyetler, baslik=metin[m.start(2):m.end(2)],
                                              kadro_kodu=metin[m.start(3):m.end(3)]))
        if not sonuclar:
            r.append(f"İlan tablosunda P{tur} kadrosu yok")
    elif specs and not bizim_spec:
        r.append("İlandaki kadrolar: " + ", ".join(f"P{n}" for n in sorted({x[2] for x in specs})) +
                 f" (ön lisans P{tur} kadrosu yok)")
    elif bizim_spec:
        bloklar = _blok_bol(t, metin, specs, tur)
        tabanlar = []
        for bas, son, s_, e_, duzen, sonraki, baslik in bloklar:
            tb = _taban_hemen(t, e_, sonraki)
            if tb is None:
                tb = _taban_genel(t[e_:sonraki])
            tabanlar.append(tb)
        ortak = _taban_genel(t) if len(specs) == 1 else None  # bir kadronun puanını diğerine aktarma
        tek = len(specs) == 1
        for (bas, son, s_, e_, duzen, sonraki, baslik), tb in zip(bloklar, tabanlar):
            if tek:
                bas, son = 0, len(t)
            tb = tb if tb is not None else ortak
            sonuclar.append(_blok_degerlendir(metin[bas:son], t[bas:son], t[max(0, s_ - 80):s_], tb, profil, puan,
                                              ehliyetler, baslik=baslik))
    elif any(x[2] == tur for x in ms) or not ms:
        # kadro tablosu yok: tüm metni tek kadro say (çok pozisyonlu olabilir, ❌ yerine ⚠️ kullan)
        if not ms:
            c.append("KPSS puan türü ilandan okunamadı")
        sonuclar.append(_blok_degerlendir(metin, t, "", _taban_genel(t), profil, puan, ehliyetler, genis=genel_baslik))
    else:
        r.append("İstenen KPSS puan türü: " + ", ".join(f"P{n}" for n in sorted({x[2] for x in ms})) + f" (sende P{tur})")

    pozitif = False
    if sonuclar:
        oks = [b for b in sonuclar if b["ok"]]
        olasi = [b for b in sonuclar if not b["r"]]
        if oks or olasi:
            sirala = lambda b: (b["ok"], b["bolum"] == "bizim", b["bolum"] == "genel", b["taban"] is not None)
            en = sorted(oks or olasi, key=sirala, reverse=True)[0]
            pozitif = bool(oks)
            if en["ad"]:
                k.insert(0, f"{'Uygun kadro' if en['ok'] else 'İncelenecek kadro'}: {en['ad']}")
            k += en["k"]
            c += en["c"]
        else:
            gorulen = []
            for b in sonuclar:
                for x in b["r"]:
                    if x not in gorulen:
                        gorulen.append(x)
            r += gorulen[:4]
    return {"karsilanan": k, "kontrol": c, "karsilanmayan": r, "pozitif": pozitif}

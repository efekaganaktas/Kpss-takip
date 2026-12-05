import requests

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept-Language": "tr-TR,tr;q=0.9",
}


class KaynakHatasi(Exception):
    pass


class Kaynak:
    ad = "kaynak"

    def getir(self, bilinen: set):  # -> list[Ilan]; bilinen: DB'deki ilan id'leri
        raise NotImplementedError

    @staticmethod
    def get(url: str, **kw) -> requests.Response:
        r = requests.get(url, headers=HEADERS, timeout=30, **kw)
        if r.status_code != 200:
            raise KaynakHatasi(f"{url} -> HTTP {r.status_code}")
        return r

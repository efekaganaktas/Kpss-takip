from .ilangov import IlanGov
from .kariyerkapisi import KariyerKapisi
from .osym import OsymDuyuru
from .iskur_esube import IskurESube
from .ek_kaynaklar import Iskur, SaglikBakanligi, KamuIlanKesif

# Sıra önemli: ilangov önce çalışır, böylece Kariyer Kapısı'ndaki tekrar ilanlar eşlenebilir.
# kamuilan.sbb.gov.tr yurt dışı IP'leri (GitHub Actions dahil) engelliyor (403), o yüzden yok.
KAYNAKLAR = [IlanGov(), KariyerKapisi(), OsymDuyuru(), Iskur(), IskurESube(), SaglikBakanligi(), KamuIlanKesif()]

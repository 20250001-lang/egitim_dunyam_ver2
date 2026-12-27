import json
import streamlit as st
from sqlalchemy import create_engine, text
from config import ayar_getir

@st.cache_resource
def get_engine():
    db_url = ayar_getir("DATABASE_URL", "").strip().strip('"').strip("'")
    if not db_url:
        st.error("❌ .env dosyasında DATABASE_URL bulunamadı! Lütfen .env dosyasını kontrol edin.")
        st.stop()
    if db_url.startswith("postgresql://"):
        db_url = db_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return create_engine(db_url, pool_pre_ping=True)

# --- CANLI SINAV TAKİP FONKSİYONLARI ---
def canli_sinav_baslat(sinav_adi, soru_sayisi):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE aktif_oturum 
            SET sinavda_mi = TRUE, sinav_adi = :ad, soru_sayisi = :sayi, baslangic_zamani = NOW()
            WHERE id = 1
        """), {"ad": sinav_adi, "sayi": int(soru_sayisi)})

def canli_sinav_bitir():
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE aktif_oturum 
            SET sinavda_mi = FALSE, sinav_adi = '', soru_sayisi = 0, baslangic_zamani = NULL
            WHERE id = 1
        """))

def canli_sinav_durumu_getir():
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(text("SELECT sinavda_mi, sinav_adi, soru_sayisi, baslangic_zamani FROM aktif_oturum WHERE id = 1")).fetchone()
        if not row:
            return False, "", 0, None
        return bool(row[0]), row[1] or "", int(row[2] or 0), row[3]

# --- İSTATİSTİK, ROZET VE HARCANAN YILDIZ SORGULARI ---
def istatistik_ve_hata_sayisi_getir():
    engine = get_engine()
    with engine.connect() as conn:
        row_s = conn.execute(text("SELECT COUNT(*), COALESCE(SUM(dogru_sayisi), 0), COALESCE(AVG(puan), 0) FROM sinav_sonuclari")).fetchone()
        row_h = conn.execute(text("SELECT COUNT(*) FROM hatali_sorular")).fetchone()
        veri = (int(row_s[0]), int(row_s[1]), float(row_s[2]))
        bekleyen_hata = int(row_h[0])
        return veri, bekleyen_hata

def harcanan_yildiz_getir():
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(text("SELECT COALESCE(SUM(harcanan_yildiz), 0) FROM odul_talepleri")).fetchone()
        return int(row[0] or 0)

# --- ÖDÜL YÖNETİMİ VE TALEPLERİ ---
def odulleri_getir(sadece_aktif=True):
    engine = get_engine()
    sorgu = "SELECT id, odul_adi, yildiz_bedeli, COALESCE(aciklama, ''), aktif_mi FROM oduller"
    if sadece_aktif:
        sorgu += " WHERE aktif_mi = TRUE"
    sorgu += " ORDER BY yildiz_bedeli ASC, id ASC"
    with engine.connect() as conn:
        return conn.execute(text(sorgu)).fetchall()

def odul_ekle(odul_adi, yildiz_bedeli, aciklama=""):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO oduller (odul_adi, yildiz_bedeli, aciklama, aktif_mi)
            VALUES (:ad, :bedel, :acik, TRUE)
        """), {"ad": odul_adi.strip(), "bedel": int(yildiz_bedeli), "acik": aciklama.strip()})

def odul_sil(odul_id):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM oduller WHERE id = :id"), {"id": int(odul_id)})

def odul_talep_et(odul_id, odul_adi, harcanan_yildiz):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO odul_talepleri (odul_id, odul_adi, harcanan_yildiz, durum)
            VALUES (:oid, :ad, :yildiz, 'Bekliyor')
        """), {"oid": int(odul_id), "ad": odul_adi, "yildiz": int(harcanan_yildiz)})

def odul_taleplerini_getir():
    engine = get_engine()
    with engine.connect() as conn:
        return conn.execute(text("""
            SELECT id, odul_adi, harcanan_yildiz, durum, talep_tarihi 
            FROM odul_talepleri 
            ORDER BY CASE WHEN durum = 'Bekliyor' THEN 0 ELSE 1 END, id DESC
        """)).fetchall()

def odul_teslim_edildi_isaretle(talep_id):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("UPDATE odul_talepleri SET durum = 'Teslim Edildi' WHERE id = :id"), {"id": int(talep_id)})
# --- SORU EKLEME, OKUMA, GÜNCELLEME, SİLME (CRUD) ---
def soru_ekle(kategori, hafta, ders, soru_tipi, soru_metni, sik_a, sik_b, sik_c, sik_d, dogru_cevap, aciklama, konu_basligi=""):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO sorular (kategori, hafta, ders, konu_basligi, soru_tipi, soru_metni, sik_a, sik_b, sik_c, sik_d, dogru_cevap, aciklama)
            VALUES (:kat, :haf, :ders, :konu, :tip, :metin, :a, :b, :c, :d, :cevap, :acik)
        """), {
            "kat": kategori, "haf": hafta, "ders": ders, "konu": konu_basligi.strip(),
            "tip": soru_tipi, "metin": soru_metni, "a": sik_a, "b": sik_b, "c": sik_c, "d": sik_d,
            "cevap": dogru_cevap, "acik": aciklama
        })

def sorulari_filtrele(kategori="Tümü", hafta="Tümü", ders="Tümü", konu_basligi=None):
    engine = get_engine()
    sorgu = """
        SELECT id, kategori, hafta, ders, soru_tipi, soru_metni, sik_a, sik_b, sik_c, sik_d, dogru_cevap, aciklama, COALESCE(konu_basligi, '')
        FROM sorular WHERE 1=1
    """
    params = {}
    if kategori != "Tümü":
        sorgu += " AND kategori = :kat"
        params["kat"] = kategori
    if hafta != "Tümü":
        sorgu += " AND hafta = :haf"
        params["haf"] = hafta
    if ders != "Tümü":
        sorgu += " AND ders = :ders"
        params["ders"] = ders
    if konu_basligi is not None:
        sorgu += " AND COALESCE(konu_basligi, '') = :konu"
        params["konu"] = konu_basligi
    sorgu += " ORDER BY id ASC"
    with engine.connect() as conn:
        return conn.execute(text(sorgu), params).fetchall()

def soru_guncelle(soru_id, kategori, hafta, ders, soru_metni, sik_a, sik_b, sik_c, sik_d, dogru_cevap, aciklama, konu_basligi=""):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE sorular 
            SET kategori = :kat, hafta = :haf, ders = :ders, konu_basligi = :konu,
                soru_metni = :metin, sik_a = :a, sik_b = :b, sik_c = :c, sik_d = :d,
                dogru_cevap = :cevap, aciklama = :acik
            WHERE id = :id
        """), {
            "kat": kategori, "haf": hafta, "ders": ders, "konu": konu_basligi.strip(),
            "metin": soru_metni, "a": sik_a, "b": sik_b, "c": sik_c, "d": sik_d,
            "cevap": dogru_cevap, "acik": aciklama, "id": int(soru_id)
        })

def soru_sil(soru_id):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM sorular WHERE id = :id"), {"id": int(soru_id)})

def farkli_haftalari_getir():
    engine = get_engine()
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT DISTINCT hafta FROM sorular WHERE hafta IS NOT NULL ORDER BY hafta DESC")).fetchall()
        return [r[0] for r in rows]

# --- HAFTALIK GRUPLAR, KONU PAKETLERİ, ÖZEL TESTLER VE HATA HAVUZU ---
def haftalik_gruplari_getir():
    engine = get_engine()
    with engine.connect() as conn:
        return conn.execute(text("""
            SELECT hafta, kategori, ders, COALESCE(konu_basligi, '') AS konu, COUNT(*) AS adet 
            FROM sorular 
            GROUP BY hafta, kategori, ders, COALESCE(konu_basligi, '')
            ORDER BY hafta DESC, ders ASC, konu ASC
        """)).fetchall()

def hafta_kategori_gruplari_getir():
    engine = get_engine()
    with engine.connect() as conn:
        return conn.execute(text("""
            SELECT hafta, kategori, COUNT(*) AS adet 
            FROM sorular 
            GROUP BY hafta, kategori 
            ORDER BY hafta DESC
        """)).fetchall()

def toplu_paket_sil(hafta, kategori, ders=None, konu_basligi=None):
    engine = get_engine()
    sorgu = "DELETE FROM sorular WHERE hafta = :haf AND kategori = :kat"
    params = {"haf": hafta, "kat": kategori}
    if ders is not None:
        sorgu += " AND ders = :ders"
        params["ders"] = ders
    if konu_basligi is not None:
        sorgu += " AND COALESCE(konu_basligi, '') = :konu"
        params["konu"] = konu_basligi
    with engine.begin() as conn:
        res = conn.execute(text(sorgu), params)
        return res.rowcount

def sinav_sorularini_getir_haftalik(hafta, kategori, ders, konu_basligi=""):
    engine = get_engine()
    with engine.connect() as conn:
        return conn.execute(text("""
            SELECT id, kategori, hafta, ders, soru_tipi, soru_metni, sik_a, sik_b, sik_c, sik_d, dogru_cevap, aciklama 
            FROM sorular 
            WHERE hafta = :haf AND kategori = :kat AND ders = :ders AND COALESCE(konu_basligi, '') = :konu
            ORDER BY id ASC
        """), {"haf": hafta, "kat": kategori, "ders": ders, "konu": konu_basligi}).fetchall()

def sinav_sorularini_getir_idler(id_listesi):
    if not id_listesi:
        return []
    engine = get_engine()
    temiz_idler = [int(i) for i in id_listesi]
    with engine.connect() as conn:
        return conn.execute(text("""
            SELECT id, kategori, hafta, ders, soru_tipi, soru_metni, sik_a, sik_b, sik_c, sik_d, dogru_cevap, aciklama 
            FROM sorular 
            WHERE id = ANY(:idler)
        """), {"idler": temiz_idler}).fetchall()

def hatali_sorulari_getir():
    engine = get_engine()
    with engine.connect() as conn:
        return conn.execute(text("""
            SELECT s.id, s.kategori, s.hafta, s.ders, s.soru_tipi, s.soru_metni, s.sik_a, s.sik_b, s.sik_c, s.sik_d, s.dogru_cevap, s.aciklama 
            FROM sorular s
            INNER JOIN hatali_sorular h ON s.id = h.soru_id
        """)).fetchall()

def derse_gore_sorular_getir(ders):
    engine = get_engine()
    with engine.connect() as conn:
        return conn.execute(text("""
            SELECT id, kategori, hafta, ders, soru_tipi, soru_metni, sik_a, sik_b, sik_c, sik_d, dogru_cevap, aciklama 
            FROM sorular 
            WHERE ders = :ders
        """), {"ders": ders}).fetchall()

def hata_durumu_guncelle(soru_id, dogru_mu):
    engine = get_engine()
    with engine.begin() as conn:
        if dogru_mu:
            conn.execute(text("DELETE FROM hatali_sorular WHERE soru_id = :id"), {"id": int(soru_id)})
        else:
            conn.execute(text("INSERT INTO hatali_sorular (soru_id) VALUES (:id) ON CONFLICT (soru_id) DO NOTHING"), {"id": int(soru_id)})

# --- ÖZEL TESTLER ---
def ozel_test_ekle(test_adi, soru_idleri):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO ozel_testler (test_adi, soru_idleri) VALUES (:ad, :idler)"), {
            "ad": test_adi, "idler": json.dumps(soru_idleri)
        })

def ozel_testleri_getir():
    engine = get_engine()
    with engine.connect() as conn:
        return conn.execute(text("SELECT id, test_adi, soru_idleri, olusturma_tarihi FROM ozel_testler ORDER BY id DESC")).fetchall()

def ozel_test_sil(test_id):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM ozel_testler WHERE id = :id"), {"id": int(test_id)})

# --- SINAV SONUÇLARI VE TEMİZLİK ---
def cozulen_gecmis_ozeti():
    engine = get_engine()
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT sinav_kodu, MAX(puan), COUNT(*) FROM sinav_sonuclari WHERE sinav_kodu != '' GROUP BY sinav_kodu")).fetchall()
        return {r[0]: {"puan": float(r[1]), "adet": int(r[2])} for r in rows}

def sinav_sonucu_kaydet(sinav_kodu, sinav_adi, hafta, toplam_soru, dogru_sayisi, yanlis_sayisi, puan, ders_detaylari, sure_saniye, cevap_detaylari, supheli_mi=False, suphe_nedeni=""):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO sinav_sonuclari (sinav_kodu, sinav_adi, hafta, toplam_soru, dogru_sayisi, yanlis_sayisi, puan, ders_detaylari, sure_saniye, cevap_detaylari, supheli_mi, suphe_nedeni)
            VALUES (:kod, :ad, :haf, :top, :dog, :yan, :puan, :detay, :sure, :cevap, :supheli, :neden)
        """), {
            "kod": sinav_kodu, "ad": sinav_adi, "haf": hafta, "top": int(toplam_soru),
            "dog": int(dogru_sayisi), "yan": int(yanlis_sayisi), "puan": float(puan),
            "detay": json.dumps(ders_detaylari), "sure": int(sure_saniye),
            "cevap": json.dumps(cevap_detaylari, ensure_ascii=False),
            "supheli": bool(supheli_mi), "neden": suphe_nedeni
        })

def tum_sinav_sonuclarini_getir():
    engine = get_engine()
    with engine.connect() as conn:
        return conn.execute(text("""
            SELECT id, sinav_adi, hafta, toplam_soru, dogru_sayisi, yanlis_sayisi, puan, ders_detaylari, sure_saniye, cevap_detaylari, supheli_mi, suphe_nedeni, tarih 
            FROM sinav_sonuclari 
            ORDER BY id DESC
        """)).fetchall()

def veritabanini_temizle(gecmisi_de_sil=False):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM hatali_sorular"))
        conn.execute(text("DELETE FROM ozel_testler"))
        conn.execute(text("DELETE FROM sorular"))
        if gecmisi_de_sil:
            conn.execute(text("DELETE FROM sinav_sonuclari"))
            conn.execute(text("DELETE FROM odul_talepleri"))
# --- VELİ BONUS YILDIZ HEDİYESİ ---
def bonus_yildiz_ekle(miktar, aciklama="Veli Motivasyon Hediyesi"):
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO bonus_yildizlar (miktar, aciklama)
            VALUES (:miktar, :aciklama)
        """), {"miktar": int(miktar), "aciklama": aciklama.strip() or "Veli Motivasyon Hediyesi"})

def toplam_bonus_yildiz_getir():
    engine = get_engine()
    with engine.connect() as conn:
        row = conn.execute(text("SELECT COALESCE(SUM(miktar), 0) FROM bonus_yildizlar")).fetchone()
        return int(row[0] or 0)

def bonus_yildiz_gecmisi_getir():
    engine = get_engine()
    with engine.connect() as conn:
        return conn.execute(text("SELECT id, miktar, aciklama, tarih FROM bonus_yildizlar ORDER BY id DESC")).fetchall()

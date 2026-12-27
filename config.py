import os
import re
import streamlit as st
from dotenv import load_dotenv

load_dotenv()

def ayar_getir(anahtar, varsayilan=""):
    deger = os.getenv(anahtar)
    if deger:
        return deger
    try:
        return st.secrets.get(anahtar, varsayilan)
    except Exception:
        return varsayilan

# Şifre ve API Anahtarları (Önce .env, bulutta ise Streamlit Secrets okur)
GEMINI_API_KEY = ayar_getir("GEMINI_API_KEY", "")
VELI_SIFRESI = str(ayar_getir("VELI_SIFRESI", "1234"))

DERSLER = ["Matematik", "Geometri", "Fen Bilimleri", "Türkçe", "Sosyal Bilgiler", "İngilizce", "Fransızca"]
KATEGORILER = ["Okul Ödevi", "Kolej Giriş Sınavı", "Ara Değerlendirme Sınavı"]

# Hızlı/Rastgele İşaretleme Koruması Ayarları
SORU_BASI_MIN_SANIYE = 12  # Soru başına minimum düşünme/okuma süresi (10 soru = 120 sn)
SUPHELI_ORT_SANIYE = 10    # Veli panelinde "Çok Hızlı/Şüpheli" uyarısı sınırı

def metin_normalizasyonu(metin):
    if not metin:
        return ""
    temiz = str(metin).lower().strip()
    temiz = re.sub(r"[.,!?;:'\"()\-]", "", temiz)
    temiz = re.sub(r"\s+", " ", temiz)
    return temiz

def sure_formatla(saniye):
    if not saniye or saniye <= 0:
        return "Belirtilmedi"
    dakika = int(saniye // 60)
    kalan_sn = int(saniye % 60)
    if dakika > 0:
        return f"{dakika} dk {kalan_sn} sn"
    return f"{kalan_sn} sn"

def seviye_ve_rozet_hesapla(istatistik_veri, bekleyen_hata):
    sinav_sayisi = istatistik_veri[0] or 0
    toplam_dogru = istatistik_veri[1] or 0
    ort_puan = float(istatistik_veri[2] or 0)

    yildiz = (toplam_dogru * 10) + (sinav_sayisi * 25)

    if yildiz < 100:
        seviye = "🌱 Seviye 1: Çaylak Kaşif"
        sonraki = 100
    elif yildiz < 300:
        seviye = "🚀 Seviye 2: Bilgi Avcısı"
        sonraki = 300
    elif yildiz < 600:
        seviye = "🧠 Seviye 3: Süper Zeka"
        sonraki = 600
    elif yildiz < 1000:
        seviye = "🦁 Seviye 4: Bilge Aslan"
        sonraki = 1000
    else:
        seviye = "👑 Seviye 5: Eğitim Şampiyonu"
        sonraki = 2000

    rozetler = []
    if sinav_sayisi >= 1:
        rozetler.append("🏅 İlk Adım Rozeti")
    if toplam_dogru >= 20:
        rozetler.append("⭐ 20 Doğru Yıldızı")
    if ort_puan >= 85 and sinav_sayisi >= 2:
        rozetler.append("🎯 Keskin Nişancı (%85+ Ort.)")
    if sinav_sayisi >= 5:
        rozetler.append("🔥 Azimli Öğrenci (5+ Sınav)")
    if bekleyen_hata == 0 and sinav_sayisi >= 1:
        rozetler.append("🛡️ Hatasız Kul Olmaz (Tüm Hatalar Telafi Edildi)")

    return yildiz, seviye, sonraki, rozetler, bekleyen_hata

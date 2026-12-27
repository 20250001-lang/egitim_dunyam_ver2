import time
import streamlit as st
from config import GEMINI_API_KEY, VELI_SIFRESI, seviye_ve_rozet_hesapla
import database as db
import ui_student
import ui_parent

st.set_page_config(page_title="Eğitim Dünyam", page_icon="🎓", layout="wide")

if "veli_yetkili" not in st.session_state:
    st.session_state["veli_yetkili"] = False

with st.sidebar:
    st.title("🎓 Eğitim Dünyam")
    rol = st.radio("Mod Seçin:", ["🎮 Öğrenci Ekranı (Sınav & Karne)", "🛠️ Veli Paneli (Şifreli)"])
    st.divider()

    if rol == "🎮 Öğrenci Ekranı (Sınav & Karne)":
        st.session_state["veli_yetkili"] = False
        veri, bekleyen_hata = db.istatistik_ve_hata_sayisi_getir()
        toplam_yildiz, seviye, sonraki, rozetler, _ = seviye_ve_rozet_hesapla(veri, bekleyen_hata)
        toplam_yildiz += db.toplam_bonus_yildiz_getir()
        harcanan = db.harcanan_yildiz_getir()
        kalan_yildiz = max(0, toplam_yildiz - harcanan)

        st.markdown(f"**{seviye}**")
        st.progress(min(toplam_yildiz / sonraki, 1.0))
        st.caption(f"🌟 Toplam Yıldız: **{toplam_yildiz}** / {sonraki}")
        st.info(f"💰 Harcanabilir Yıldız: **{kalan_yildiz} ⭐**")
        if bekleyen_hata > 0:
            st.warning(f"🩹 Telafi Bekleyen Hata: **{bekleyen_hata} Soru**")
        st.divider()
        menu = st.radio("Öğrenci Menüsü:", [
            "🚀 Sınav & Ödev Çöz",
            "🎁 Ödül Dükkanım",
            "🏆 Başarı Karnem & Rozetler"
        ])
    else:
        if not st.session_state["veli_yetkili"]:
            st.info("🔒 Veli Paneli Kilitli")
            menu = "🔒 Veli Girişi"
        else:
            if GEMINI_API_KEY:
                api_key = GEMINI_API_KEY
                st.success("✅ API Anahtarı Aktif")
            else:
                api_key = st.text_input("Google Gemini API Anahtarınız", type="password")
            st.divider()
            menu = st.radio("Veli Menüsü:", [
                "📊 Öğrenci Takip & Analiz",
                "📸 Çoklu Ders Ödev Yükle",
                "✍️ Manuel Soru Ekle",
                "🎯 Özel Test Hazırla",
                "📚 Soru Bankası & Arşiv",
                "🎁 Ödül Yönetimi & Talepler"
            ])
            st.divider()
            if st.button("🔒 Veli Panelinden Çıkış Yap"):
                st.session_state["veli_yetkili"] = False
                st.rerun()

if menu == "🔒 Veli Girişi":
    st.header("🔒 Veli Paneli Girişi")
    st.write("Soru yükleme, test hazırlama ve öğrenci analiz alanlarına erişmek için lütfen veli şifresini girin.")

    with st.form("veli_giris_formu"):
        girilen_sifre = st.text_input("Veli Şifresi:", type="password", placeholder="Şifrenizi yazın...")
        giris_butonu = st.form_submit_button("🔓 Giriş Yap", type="primary")

    if giris_butonu:
        if girilen_sifre == VELI_SIFRESI:
            st.session_state["veli_yetkili"] = True
            st.success("✅ Giriş başarılı! Yönlendiriliyorsunuz...")
            time.sleep(0.4)
            st.rerun()
        else:
            st.error("❌ Hatalı şifre! Lütfen tekrar deneyin.")

elif menu == "🚀 Sınav & Ödev Çöz":
    ui_student.ogrenci_sinav_ekranini_ciz()

elif menu == "🎁 Ödül Dükkanım":
    ui_student.ogrenci_odul_dukkani_ciz()

elif menu == "🏆 Başarı Karnem & Rozetler":
    ui_student.ogrenci_karne_ekranini_ciz()

elif menu == "📊 Öğrenci Takip & Analiz":
    ui_parent.veli_takip_ekranini_ciz()

elif menu == "📸 Çoklu Ders Ödev Yükle":
    ui_parent.coklu_odev_yukleme_ekranini_ciz(api_key)

elif menu == "✍️ Manuel Soru Ekle":
    ui_parent.manuel_soru_ekleme_ekranini_ciz()

elif menu == "🎯 Özel Test Hazırla":
    ui_parent.ozel_test_hazirlama_ekranini_ciz()

elif menu == "📚 Soru Bankası & Arşiv":
    ui_parent.soru_bankasi_ekranini_ciz()

elif menu == "🎁 Ödül Yönetimi & Talepler":
    ui_parent.veli_odul_yonetimi_ciz()

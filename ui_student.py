import json
import time
import random
from datetime import datetime
import pandas as pd
import streamlit as st
from config import (
    DERSLER,
    KATEGORILER,
    SORU_BASI_MIN_SANIYE,
    SUPHELI_ORT_SANIYE,
    metin_normalizasyonu,
    sure_formatla,
    seviye_ve_rozet_hesapla,
)
import database as db

def _sinavi_oturumda_baslat(sorular, sinav_kodu, sinav_adi, hafta):
    st.session_state["aktif_sinav_sorulari"] = sorular
    st.session_state["aktif_sinav_kodu"] = sinav_kodu
    st.session_state["aktif_sinav_adi"] = sinav_adi
    st.session_state["aktif_sinav_hafta"] = hafta
    st.session_state["sinav_baslangic_zamani"] = time.time()
    db.canli_sinav_baslat(sinav_adi, len(sorular))
    st.rerun()

def _ogrenci_kategori_ozeti_ciz(gruplar, cozulen_gecmis):
    st.subheader("📊 Genel Test Durumum")
    cols = st.columns(len(KATEGORILER))
    ikonlar = {"Okul Ödevi": "📘", "Kolej Giriş Sınavı": "🎓", "Ara Değerlendirme Sınavı": "📙"}

    for idx, kat in enumerate(KATEGORILER):
        kat_gruplari = [g for g in gruplar if g[1] == kat]
        toplam_test = len(kat_gruplari)
        cozulen_test = 0
        for h_adi, kat_adi, d_adi, konu_adi, _ in kat_gruplari:
            kod = f"HAFTA_{h_adi}_{kat_adi}_{d_adi}_{konu_adi}" if konu_adi else f"HAFTA_{h_adi}_{kat_adi}_{d_adi}"
            if kod in cozulen_gecmis:
                cozulen_test += 1
        kalan = toplam_test - cozulen_test
        with cols[idx]:
            st.metric(
                label=f"{ikonlar.get(kat, '📚')} {kat}",
                value=f"{cozulen_test} / {toplam_test} Test",
                delta=f"{kalan} Yeni Test" if kalan > 0 else "Hepsi Tamam! 🎉",
                delta_color="inverse" if kalan > 0 else "normal"
            )

def ogrenci_sinav_ekranini_ciz():
    st.header("🚀 Sınav ve Ödev Merkezi")

    if "aktif_sinav_sorulari" not in st.session_state:
        cozulen_gecmis = db.cozulen_gecmis_ozeti()
        _, hata_sayisi = db.istatistik_ve_hata_sayisi_getir()
        haftalik_ders_gruplari = db.haftalik_gruplari_getir()
        hatali_id_seti = {s[0] for s in db.hatali_sorulari_getir()}

        _ogrenci_kategori_ozeti_ciz(haftalik_ders_gruplari, cozulen_gecmis)
        st.divider()

        sinav_turu = st.radio("Ne çözmek istersin?", [
            "🔥 Bu Haftanın Ödevleri & Sınavları",
            "🕰️ Geçmiş Hafta Ödevleri (Arşiv)",
            "📝 Velimin Hazırladığı Özel Testler",
            f"🩹 Hatalarımı Telafi Et ({hata_sayisi} Soru)",
            "📚 Derse Göre Hızlı Alıştırma"
        ])

        st.divider()

        def _kod_uret(g):
            h_adi, kat_adi, d_adi, konu_adi, _ = g
            return f"HAFTA_{h_adi}_{kat_adi}_{d_adi}_{konu_adi}" if konu_adi else f"HAFTA_{h_adi}_{kat_adi}_{d_adi}"

        def _paket_sekmelerini_ciz(hedef_liste):
            if not hedef_liste:
                st.info("Bu alanda henüz gösterilecek bir ödev veya sınav bulunmuyor.")
                return

            okul_odevleri = [g for g in hedef_liste if g[1] == "Okul Ödevi"]
            kolej_sinavlari = [g for g in hedef_liste if g[1] == "Kolej Giriş Sınavı"]
            ara_sinavlar = [g for g in hedef_liste if g[1] == "Ara Değerlendirme Sınavı"]

            yeni_okul = sum(1 for g in okul_odevleri if _kod_uret(g) not in cozulen_gecmis)
            yeni_kolej = sum(1 for g in kolej_sinavlari if _kod_uret(g) not in cozulen_gecmis)
            yeni_ara = sum(1 for g in ara_sinavlar if _kod_uret(g) not in cozulen_gecmis)

            b_okul = f"📘 Okul Ödevlerim ({yeni_okul} Yeni!)" if yeni_okul > 0 else "📘 Okul Ödevlerim ✅"
            b_kolej = f"🎓 Kolej Giriş Sınavı ({yeni_kolej} Yeni!)" if yeni_kolej > 0 else "🎓 Kolej Giriş Sınavı ✅"
            b_ara = f"📙 Ara Değerlendirme Sınavları ({yeni_ara} Yeni!)" if yeni_ara > 0 else "📙 Ara Değerlendirme Sınavları ✅"

            t_okul, t_kolej, t_ara = st.tabs([b_okul, b_kolej, b_ara])

            def _kart_listesi(liste, bos_msg, ikon):
                if not liste:
                    st.info(bos_msg)
                    return
                for g in liste:
                    h_adi, kat_adi, d_adi, konu_adi, s_sayisi = g
                    sinav_kodu = _kod_uret(g)
                    cozuldu_mu = sinav_kodu in cozulen_gecmis
                    baslik_konu = f" ({konu_adi})" if konu_adi else ""

                    tum_paket_sorulari = db.sinav_sorularini_getir_haftalik(h_adi, kat_adi, d_adi, konu_adi)
                    kalan_hatali_sorular = [s for s in tum_paket_sorulari if s[0] in hatali_id_seti]

                    with st.container(border=True):
                        c1, c2, c3 = st.columns([3, 2, 1])
                        with c1:
                            st.markdown(f"### {ikon} {d_adi}{baslik_konu} — `{h_adi}`")
                            st.write(f"Toplam **{s_sayisi}** soru içeriyor.")
                        with c2:
                            if cozuldu_mu:
                                en_yuksek = cozulen_gecmis[sinav_kodu]["puan"]
                                if kalan_hatali_sorular:
                                    st.warning(f"✅ **Çözüldü (Puan: {en_yuksek})**\n\n🩹 Telafi bekleyen **{len(kalan_hatali_sorular)} yanlış/boş** soru var.")
                                else:
                                    st.success("🏆 **Tamamlandı! (100/100)**\n\nTüm sorular doğru çözüldü!")
                            else:
                                st.error("🚨 **YENİ! (Çözülmedi)**\n\nHemen çözüp yıldızları topla!")
                        with c3:
                            st.write("")
                            if not cozuldu_mu:
                                if st.button("▶️ Başla", key=f"btn_{sinav_kodu}", type="primary"):
                                    if tum_paket_sorulari:
                                        sinav_tam_ad = f"{d_adi}{baslik_konu} - {h_adi} ({kat_adi})"
                                        _sinavi_oturumda_baslat(tum_paket_sorulari, sinav_kodu, sinav_tam_ad, h_adi)
                            elif kalan_hatali_sorular:
                                if st.button(f"🩹 Hataları Çöz ({len(kalan_hatali_sorular)})", key=f"btn_hata_{sinav_kodu}", type="primary"):
                                    sinav_tam_ad = f"{d_adi}{baslik_konu} - Hata Telafisi"
                                    _sinavi_oturumda_baslat(kalan_hatali_sorular, sinav_kodu, sinav_tam_ad, h_adi)
                            else:
                                st.button("✅ Tamamlandı", key=f"btn_tamam_{sinav_kodu}", disabled=True)

            with t_okul:
                _kart_listesi(okul_odevleri, "Bu bölümde Okul Ödevi bulunmuyor.", "📘")
            with t_kolej:
                _kart_listesi(kolej_sinavlari, "Bu bölümde Kolej Giriş Sınavı çalışması bulunmuyor.", "🎓")
            with t_ara:
                _kart_listesi(ara_sinavlar, "Bu bölümde Ara Değerlendirme Sınavı bulunmuyor.", "📙")

        simdi = datetime.now()
        guncel_hafta_etiket = f"{simdi.year} - {simdi.isocalendar()[1]:02d}. Hafta"
        if sinav_turu == "🔥 Bu Haftanın Ödevleri & Sınavları":
            bu_hafta_listesi = [g for g in haftalik_ders_gruplari if g[0] == guncel_hafta_etiket]
            st.subheader(f"📅 {guncel_hafta_etiket} Ödevleri ve Sınavları")
            if not bu_hafta_listesi:
                st.info(f"Bu hafta (**{guncel_hafta_etiket}**) için henüz yeni bir ödev yüklenmemiş. Geçmiş haftalara ait ödevleri **'🕰️ Geçmiş Hafta Ödevleri'** sekmesinden çözebilirsin.")
            else:
                _paket_sekmelerini_ciz(bu_hafta_listesi)

        elif sinav_turu == "🕰️ Geçmiş Hafta Ödevleri (Arşiv)":
            gecmis_listesi = [g for g in haftalik_ders_gruplari if g[0] != guncel_hafta_etiket]
            st.subheader("🕰️ Geçmiş Hafta ve Dönem Ödevleri")
            if not gecmis_listesi:
                st.info("Geçmiş haftalara ait henüz kayıtlı bir ödev bulunmuyor.")
            else:
                gecmis_haftalar = sorted(list(set(g[0] for g in gecmis_listesi if g[0])), reverse=True)
                secilen_gecmis_hafta = st.selectbox("İncelemek İstediğin Geçmiş Haftayı Seç:", ["Tüm Geçmiş Haftalar"] + gecmis_haftalar)
                if secilen_gecmis_hafta != "Tüm Geçmiş Haftalar":
                    filtreli_gecmis = [g for g in gecmis_listesi if g[0] == secilen_gecmis_hafta]
                else:
                    filtreli_gecmis = gecmis_listesi
                _paket_sekmelerini_ciz(filtreli_gecmis)

        elif sinav_turu == "📝 Velimin Hazırladığı Özel Testler":
            testler = db.ozel_testleri_getir()
            if not testler:
                st.info("Henüz hazırlanmış özel bir test bulunmuyor.")
            else:
                for t_id, t_adi, s_idleri_json, tarih in testler:
                    s_idleri = json.loads(s_idleri_json)
                    sinav_kodu = f"OZEL_{t_id}"
                    cozuldu_mu = sinav_kodu in cozulen_gecmis
                    tarih_str = str(tarih)[:10]

                    tum_ozel_sorular = db.sinav_sorularini_getir_idler(s_idleri)
                    kalan_ozel_hatalar = [s for s in tum_ozel_sorular if s[0] in hatali_id_seti]

                    with st.container(border=True):
                        c1, c2, c3 = st.columns([3, 2, 1])
                        with c1:
                            st.markdown(f"### 🎯 {t_adi}")
                            st.caption(f"Oluşturulma: {tarih_str} | **{len(s_idleri)} Soru**")
                        with c2:
                            if cozuldu_mu:
                                if kalan_ozel_hatalar:
                                    st.warning(f"✅ **Çözüldü (Puan: {cozulen_gecmis[sinav_kodu]['puan']})**\n\n🩹 **{len(kalan_ozel_hatalar)} yanlış/boş** soru bekliyor.")
                                else:
                                    st.success("🏆 **Tamamlandı! (100/100)**\n\nTüm sorular doğru çözüldü!")
                            else:
                                st.warning("🆕 **Yeni Özel Test! (Çözülmedi)**")
                        with c3:
                            st.write("")
                            if not cozuldu_mu:
                                if st.button("▶️ Başla", key=f"ozel_btn_{t_id}", type="primary"):
                                    if tum_ozel_sorular:
                                        _sinavi_oturumda_baslat(tum_ozel_sorular, sinav_kodu, t_adi, "Özel Karma")
                            elif kalan_ozel_hatalar:
                                if st.button(f"🩹 Hataları Çöz ({len(kalan_ozel_hatalar)})", key=f"ozel_hata_{t_id}", type="primary"):
                                    _sinavi_oturumda_baslat(kalan_ozel_hatalar, sinav_kodu, f"{t_adi} - Hata Telafisi", "Özel Karma")
                            else:
                                st.button("✅ Tamamlandı", key=f"ozel_tamam_{t_id}", disabled=True)

        elif sinav_turu.startswith("🩹 Hatalarımı Telafi Et"):
            st.subheader("🩹 Hata Telafi Merkezi")
            if hata_sayisi == 0:
                st.success("🎉 Harikasın! Şu an telafi etmen gereken hiçbir yanlış sorun yok.")
            else:
                st.info(f"Daha önceki sınavlarda yanlış yaptığın veya boş bıraktığın **{hata_sayisi} soru** burada bekliyor.")
                if st.button("🩹 Hata Telafi Sınavını Başlat", type="primary"):
                    sorular = db.hatali_sorulari_getir()
                    if sorular:
                        _sinavi_oturumda_baslat(sorular, f"TELAFI_{datetime.now().strftime('%Y%m%d%H%M')}", "Hata Telafi Sınavı", "Telafi")

        elif sinav_turu == "📚 Derse Göre Hızlı Alıştırma":
            col_d, col_s = st.columns(2)
            with col_d:
                secilen_ders = st.selectbox("Ders Seç:", DERSLER)
            with col_s:
                soru_limiti = st.slider("Kaç soru çözmek istersin?", min_value=1, max_value=30, value=5)

            if st.button("▶️ Alıştırmayı Başlat", type="primary"):
                tum_d_sorulari = db.derse_gore_sorular_getir(secilen_ders)
                if not tum_d_sorulari:
                    st.warning(f"{secilen_ders} dersinde henüz kayıtlı soru yok.")
                else:
                    secilen_sorular = random.sample(tum_d_sorulari, min(soru_limiti, len(tum_d_sorulari)))
                    _sinavi_oturumda_baslat(secilen_sorular, f"ALISTIRMA_{secilen_ders}", f"{secilen_ders} Hızlı Alıştırma", "Alıştırma")
    # AKTİF SINAV EKRANI (Enter tuşu tetiklemesini önlemek için st.form kullanılmaz)
    else:
        sorular = st.session_state["aktif_sinav_sorulari"]
        sinav_adi = st.session_state["aktif_sinav_adi"]
        baslangic = st.session_state.get("sinav_baslangic_zamani", time.time())
        min_gereken_sn = len(sorular) * SORU_BASI_MIN_SANIYE

        st.subheader(f"📝 {sinav_adi} (Toplam {len(sorular)} Soru)")
        st.info(f"Şıklı sorularda doğru şıkkı seç, yazılı sorularda cevabını kutucuğa yaz. Her soruyu dikkatlice okuman için en az **{sure_formatla(min_gereken_sn)}** düşünme süresi tanımlanmıştır.")

        ogrenci_cevaplari = {}
        for idx, s in enumerate(sorular):
            s_id, s_kat, s_hafta, s_ders, s_tipi, s_metin, s_a, s_b, s_c, s_d, s_dogru, s_aciklama = s
            tip_etiketi = "Çoktan Seçmeli" if s_tipi == "coktan_secmeli" else "Yazılı / Boşluk Doldurma"
            st.markdown(f"#### Soru {idx+1} `[{s_ders} | {tip_etiketi}]`")
            st.write(s_metin)

            if s_tipi == "klasik" or (not s_a and not s_b):
                yazili_cevap = st.text_input(
                    f"Soru {idx+1} Cevabını Yaz:",
                    placeholder="Cevabını buraya yaz...",
                    key=f"sinav_txt_{s_id}_{idx}"
                )
                ogrenci_cevaplari[idx] = yazili_cevap.strip() if yazili_cevap.strip() else "BOŞ"
            else:
                secenekler = []
                if s_a: secenekler.append(f"A) {s_a}")
                if s_b: secenekler.append(f"B) {s_b}")
                if s_c: secenekler.append(f"C) {s_c}")
                if s_d: secenekler.append(f"D) {s_d}")
                secim = st.radio(
                    f"Soru {idx+1} Cevabın:",
                    secenekler,
                    index=None,
                    key=f"sinav_q_{s_id}_{idx}",
                    label_visibility="collapsed"
                )
                ogrenci_cevaplari[idx] = secim[0] if secim else "BOŞ"
            st.divider()

        col_bitir, col_sonra = st.columns([3, 1])
        with col_bitir:
            bitir_butonu = st.button("🏁 Sınavı Bitir ve Sonucumu Gör", type="primary")
        with col_sonra:
            sonra_butonu = st.button("⏸️ Daha Sonra Çöz (Çık)")

        if sonra_butonu:
            db.canli_sinav_bitir()
            st.session_state.pop("desen_uyarisi_goruldu", None)
            del st.session_state["aktif_sinav_sorulari"]
            st.rerun()

        if bitir_butonu:
            gecen_sure_sn = int(time.time() - baslangic)
            toplam = len(sorular)

            if gecen_sure_sn < min_gereken_sn:
                kalan = min_gereken_sn - gecen_sure_sn
                st.error(f"⏳ **Çok Hızlı Geçtin!** Soruları gerçekten okuyup düşündüğünden emin olmak için **{sure_formatla(kalan)}** daha cevaplarını kontrol etmelisin.")
                st.stop()

            sikli_cevaplar = [
                ogrenci_cevaplari[i] for i, s in enumerate(sorular)
                if s[4] == "coktan_secmeli" and ogrenci_cevaplari[i] in ["A", "B", "C", "D"]
            ]
            ayni_sik_tekrari = len(sikli_cevaplar) >= 5 and len(set(sikli_cevaplar)) == 1
            if ayni_sik_tekrari and not st.session_state.get("desen_uyarisi_goruldu"):
                st.session_state["desen_uyarisi_goruldu"] = True
                st.warning(f"⚠️ Tüm sorularda aynı şıkkı (**{sikli_cevaplar[0]}**) işaretlemişsin! Eminsen cevaplarını kontrol edip tekrar **Sınavı Bitir** butonuna basabilirsin.")
                st.stop()

            supheli_mi = False
            suphe_nedenleri = []
            if toplam > 0 and (gecen_sure_sn / toplam) < SUPHELI_ORT_SANIYE:
                supheli_mi = True
                suphe_nedenleri.append(f"Soru başı {round(gecen_sure_sn / toplam, 1)} sn (Çok Hızlı)")
            if ayni_sik_tekrari:
                supheli_mi = True
                suphe_nedenleri.append(f"Tümü {sikli_cevaplar[0]} şıkkı işaretlendi")

            dogru = 0
            yanlis = 0
            bos = 0
            ders_istatistik = {}
            sonuc_listesi = []
            cevap_kayit_listesi = []

            for idx, s in enumerate(sorular):
                s_id, s_kat, s_hafta, ders_adi, s_tipi, s_metin, s_a, s_b, s_c, s_d, dogru_raw, s_acik = s
                dogru_cevap_ham = str(dogru_raw).strip()
                verilen_cevap = ogrenci_cevaplari[idx]

                if ders_adi not in ders_istatistik:
                    ders_istatistik[ders_adi] = {"dogru": 0, "toplam": 0}
                ders_istatistik[ders_adi]["toplam"] += 1

                dogru_mu = False
                if verilen_cevap == "BOŞ":
                    bos += 1
                    durum_metni = "Boş"
                elif s_tipi == "klasik" or (not s_a and not s_b):
                    if metin_normalizasyonu(verilen_cevap) == metin_normalizasyonu(dogru_cevap_ham):
                        dogru_mu = True
                        durum_metni = "Doğru"
                    else:
                        yanlis += 1
                        durum_metni = "Yanlış"
                else:
                    if verilen_cevap.upper() == dogru_cevap_ham.upper()[:1]:
                        dogru_mu = True
                        durum_metni = "Doğru"
                    else:
                        yanlis += 1
                        durum_metni = "Yanlış"

                if dogru_mu:
                    dogru += 1
                    ders_istatistik[ders_adi]["dogru"] += 1

                db.hata_durumu_guncelle(s_id, dogru_mu)

                sonuc_listesi.append((dogru_mu, verilen_cevap, dogru_cevap_ham))
                cevap_kayit_listesi.append({
                    "soru_no": idx + 1,
                    "ders": ders_adi,
                    "soru": s_metin,
                    "verilen": verilen_cevap,
                    "dogru": dogru_cevap_ham,
                    "durum": durum_metni
                })

            puan = round((dogru / toplam) * 100, 1) if toplam > 0 else 0

            db.sinav_sonucu_kaydet(
                st.session_state["aktif_sinav_kodu"],
                sinav_adi,
                st.session_state["aktif_sinav_hafta"],
                toplam,
                dogru,
                yanlis + bos,
                puan,
                ders_istatistik,
                gecen_sure_sn,
                cevap_kayit_listesi,
                supheli_mi,
                " | ".join(suphe_nedenleri)
            )
            db.canli_sinav_bitir()
            st.session_state.pop("desen_uyarisi_goruldu", None)

            st.balloons()
            st.success(f"🎉 Harika iş çıkardın! **{sinav_adi}** ({sure_formatla(gecen_sure_sn)}) tamamlandı!")

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("🏆 Başarı Puanın (100 Üzerinden)", f"{puan} Puan")
            m2.metric("✅ Doğru Sayısı", f"{dogru} / {toplam}")
            m3.metric("❌ Yanlış Sayısı", f"{yanlis}")
            m4.metric("⏱️ Geçen Süre", sure_formatla(gecen_sure_sn))

            st.subheader("📊 Ders Bazlı Performansın (100 Puan Üzerinden)")
            d_cols = st.columns(len(ders_istatistik))
            for i, (d_ad, veri) in enumerate(ders_istatistik.items()):
                d_puan = round((veri["dogru"] / veri["toplam"]) * 100, 1)
                d_cols[i].metric(label=d_ad, value=f"{d_puan} Puan", delta=f"{veri['dogru']}/{veri['toplam']} Doğru")

            st.divider()
            st.subheader("🔍 Soru Çözümleri ve Öğretmen Açıklamaları")
            for idx, s in enumerate(sorular):
                s_id, s_kat, s_hafta, d_ad, s_tipi, s_metin, s_a, s_b, s_c, s_d, dogru_raw, s_acik = s
                dogru_mu, verilen, dogru_c = sonuc_listesi[idx]
                if dogru_mu:
                    with st.expander(f"✅ Soru {idx+1} [{d_ad}] - DOĞRU! (Senin Cevabın: {verilen})"):
                        st.write(f"**Soru:** {s_metin}")
                        st.info(f"**Öğretmen Çözümü:** {s_acik}")
                else:
                    with st.expander(f"❌ Soru {idx+1} [{d_ad}] - YANLIŞ/BOŞ (Senin Cevabın: {verilen} | Doğru Cevap: {dogru_c})", expanded=True):
                        st.write(f"**Soru:** {s_metin}")
                        if s_tipi == "coktan_secmeli" and s_a:
                            sik_metinleri = [x for x in [f"A) {s_a}" if s_a else "", f"B) {s_b}" if s_b else "", f"C) {s_c}" if s_c else "", f"D) {s_d}" if s_d else ""] if x]
                            st.write(" | ".join(sik_metinleri))
                        st.warning(f"**5. Sınıf Çözüm Açıklaması:**\n\n{s_acik}")

            if st.button("🔄 Ödev ve Sınav Listesine Dön", type="primary"):
                del st.session_state["aktif_sinav_sorulari"]
                st.rerun()
def ogrenci_odul_dukkani_ciz():
    st.header("🎁 Yıldız Ödül Dükkanım")

    veri, bekleyen_hata = db.istatistik_ve_hata_sayisi_getir()
    toplam_yildiz, _, _, _, _ = seviye_ve_rozet_hesapla(veri, bekleyen_hata)
    toplam_yildiz += db.toplam_bonus_yildiz_getir()
    harcanan = db.harcanan_yildiz_getir()
    kalan_yildiz = max(0, toplam_yildiz - harcanan)

    c1, c2, c3 = st.columns(3)
    c1.metric("🌟 Toplam Kazanılan Yıldız", f"{toplam_yildiz} ⭐")
    c2.metric("🛍️ Harcanan Yıldız", f"{harcanan} ⭐")
    c3.metric("💰 Harcanabilir Bakiyen", f"{kalan_yildiz} ⭐")

    bonuslar = db.bonus_yildiz_gecmisi_getir()
    if bonuslar:
        with st.expander(f"🎉 Velimden Gelen Motivasyon Yıldızları ({len(bonuslar)} Hediye)"):
            for b_id, b_miktar, b_aciklama, b_tarih in bonuslar:
                st.success(f"**+{b_miktar} ⭐** — {b_aciklama} *({str(b_tarih)[:16]})*")

    st.divider()

    tab_vitrin, tab_taleplerim = st.tabs(["🏪 Ödül Vitrini", "📜 Ödül Taleplerim"])

    with tab_vitrin:
        oduller = db.odulleri_getir(sadece_aktif=True)
        if not oduller:
            st.info("Henüz dükkana eklenmiş bir ödül bulunmuyor. Velinden yeni ödüller eklemesini isteyebilirsin!")
        else:
            for o_id, o_ad, o_bedel, o_acik, _ in oduller:
                with st.container(border=True):
                    col_bilgi, col_fiyat, col_islem = st.columns([3, 1, 1])
                    with col_bilgi:
                        st.markdown(f"### {o_ad}")
                        if o_acik:
                            st.write(o_acik)
                    with col_fiyat:
                        st.metric("Bedel", f"{o_bedel} ⭐")
                    with col_islem:
                        st.write("")
                        if kalan_yildiz >= o_bedel:
                            if st.button("🎁 Ödülü İste", key=f"talep_btn_{o_id}", type="primary"):
                                db.odul_talep_et(o_id, o_ad, o_bedel)
                                st.balloons()
                                st.success(f"Harika! '{o_ad}' talebin veliye iletildi!")
                                time.sleep(0.8)
                                st.rerun()
                        else:
                            eksik = o_bedel - kalan_yildiz
                            st.caption(f"🔒 {eksik} ⭐ daha gerekli")

    with tab_taleplerim:
        talepler = db.odul_taleplerini_getir()
        if not talepler:
            st.info("Henüz bir ödül talebinde bulunmadın.")
        else:
            for t_id, t_ad, t_yildiz, t_durum, t_tarih in talepler:
                with st.container(border=True):
                    k1, k2 = st.columns([3, 1])
                    with k1:
                        st.markdown(f"**🎁 {t_ad}** ({t_yildiz} ⭐)")
                        st.caption(f"Talep Tarihi: {str(t_tarih)[:16]}")
                    with k2:
                        if t_durum == "Bekliyor":
                            st.warning("⏳ Veli Onayı / Teslim Bekliyor")
                        else:
                            st.success("✅ Teslim Edildi!")

def ogrenci_karne_ekranini_ciz():
    st.header("🏆 Öğrenci Başarı Karnesi, Rozetler ve Gelişim Analizi")

    veri, bekleyen_hata = db.istatistik_ve_hata_sayisi_getir()
    yildiz, seviye, sonraki, rozetler, _ = seviye_ve_rozet_hesapla(veri, bekleyen_hata)
    yildiz += db.toplam_bonus_yildiz_getir()

    st.subheader("🎖️ Kazanılan Başarı Rozetleri")
    if rozetler:
        r_cols = st.columns(len(rozetler))
        for idx, r_ad in enumerate(rozetler):
            r_cols[idx].success(f"**{r_ad}**")
    else:
        st.info("İlk sınavını tamamladığında ilk rozetini kazanacaksın!")

    st.divider()

    sonuclar = db.tum_sinav_sonuclarini_getir()

    if not sonuclar:
        st.info("Henüz çözülmüş bir sınav bulunmuyor.")
        return

    toplam_sinav = len(sonuclar)
    toplam_cozulen_soru = sum(r[3] for r in sonuclar)
    toplam_dogru = sum(r[4] for r in sonuclar)
    genel_ortalama = round((toplam_dogru / toplam_cozulen_soru) * 100, 1) if toplam_cozulen_soru > 0 else 0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("🎯 Genel Başarı Ortalaması", f"{genel_ortalama} / 100")
    k2.metric("📝 Tamamlanan Sınav", f"{toplam_sinav} Adet")
    k3.metric("🧠 Toplam Çözülen Soru", f"{toplam_cozulen_soru} Soru")
    k4.metric("⭐ Toplam Yıldız Puanı", f"{yildiz} ⭐")

    st.divider()

    st.subheader("📚 Derslere Göre Başarı Puanları (100 Üzerinden)")
    ders_toplamlar = {d: {"dogru": 0, "toplam": 0} for d in DERSLER}

    for r in sonuclar:
        detay = json.loads(r[7])
        for d_ad, v in detay.items():
            if d_ad in ders_toplamlar:
                ders_toplamlar[d_ad]["dogru"] += v["dogru"]
                ders_toplamlar[d_ad]["toplam"] += v["toplam"]

    grafik_verisi = []
    d_cols = st.columns(4)
    for idx, d in enumerate(DERSLER):
        d_dogru = ders_toplamlar[d]["dogru"]
        d_top = ders_toplamlar[d]["toplam"]
        d_puan = round((d_dogru / d_top) * 100, 1) if d_top > 0 else 0

        with d_cols[idx % 4]:
            st.metric(label=d, value=f"{d_puan} Puan", delta=f"{d_dogru}/{d_top} Doğru" if d_top > 0 else "Soru Çözülmedi")

        if d_top > 0:
            grafik_verisi.append({"Ders": d, "100 Üzerinden Puan": d_puan})

    if grafik_verisi:
        df_grafik = pd.DataFrame(grafik_verisi).set_index("Ders")
        st.bar_chart(df_grafik)

    st.divider()

    st.subheader("📅 Haftalık Başarı Özeti")
    hafta_ozet = {}
    for r in sonuclar:
        h_adi = r[2] if r[2] else "Genel"
        if h_adi not in hafta_ozet:
            hafta_ozet[h_adi] = {"dogru": 0, "toplam": 0, "sinav_sayisi": 0}
        hafta_ozet[h_adi]["dogru"] += r[4]
        hafta_ozet[h_adi]["toplam"] += r[3]
        hafta_ozet[h_adi]["sinav_sayisi"] += 1

    hafta_tablosu = []
    for h_ad, h_veri in hafta_ozet.items():
        h_puan = round((h_veri["dogru"] / h_veri["toplam"]) * 100, 1) if h_veri["toplam"] > 0 else 0
        hafta_tablosu.append({
            "Hafta / Dönem": h_ad,
            "Çözülen Test": h_veri["sinav_sayisi"],
            "Toplam Soru": h_veri["toplam"],
            "Doğru Sayısı": h_veri["dogru"],
            "Başarı Puanı (100 Üzerinden)": f"{h_puan} Puan"
        })
    st.table(pd.DataFrame(hafta_tablosu))

    st.subheader("📜 Tamamlanan Sınav Geçmişi")
    gecmis_tablo = []
    for r in sonuclar:
        gecmis_tablo.append({
            "Tarih": str(r[12])[:16],
            "Sınav Adı": r[1],
            "Hafta": r[2],
            "Soru": r[3],
            "Doğru": r[4],
            "Yanlış/Boş": r[5],
            "Süre": sure_formatla(r[8]),
            "Puan": f"{r[6]} / 100"
        })
    st.dataframe(pd.DataFrame(gecmis_tablo), use_container_width=True)

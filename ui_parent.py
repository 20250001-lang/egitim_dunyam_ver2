import json
import time
import random
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta
import pandas as pd
import streamlit as st
from config import DERSLER, KATEGORILER, sure_formatla
import database as db
import ai_helper

def kategori_ilerleme_kartlarini_ciz():
    gruplar = db.haftalik_gruplari_getir()
    cozulen = db.cozulen_gecmis_ozeti()

    st.subheader("📊 Kategori Bazlı Test Durumu (Çözülen / Yüklenen)")
    cols = st.columns(len(KATEGORILER))
    ikonlar = {"Okul Ödevi": "📘", "Kolej Giriş Sınavı": "🎓", "Ara Değerlendirme Sınavı": "📙"}

    for idx, kat in enumerate(KATEGORILER):
        kat_gruplari = [g for g in gruplar if g[1] == kat]
        toplam_test = len(kat_gruplari)
        cozulen_test = 0
        for h_adi, kat_adi, d_adi, konu_adi, _ in kat_gruplari:
            kod = f"HAFTA_{h_adi}_{kat_adi}_{d_adi}_{konu_adi}" if konu_adi else f"HAFTA_{h_adi}_{kat_adi}_{d_adi}"
            if kod in cozulen:
                cozulen_test += 1
        kalan_test = toplam_test - cozulen_test
        with cols[idx]:
            st.metric(
                label=f"{ikonlar.get(kat, '📚')} {kat}",
                value=f"{cozulen_test} / {toplam_test} Test",
                delta=f"{kalan_test} Bekliyor" if kalan_test > 0 else "Tamamı Çözüldü ✅",
                delta_color="inverse" if kalan_test > 0 else "normal"
            )

def canli_sinav_uyarisini_goster():
    sinavda_mi, sinav_adi, soru_sayisi, baslangic = db.canli_sinav_durumu_getir()
    if sinavda_mi:
        gecen_metin = ""
        if baslangic is not None:
            try:
                simdi = datetime.now(timezone.utc)
                if baslangic.tzinfo is None:
                    baslangic = baslangic.replace(tzinfo=timezone.utc)
                gecen_sn = max(0, int((simdi - baslangic).total_seconds()))
                gecen_metin = f" | Geçen Süre: **{sure_formatla(gecen_sn)}**"
            except Exception:
                pass
        st.success(f"🟢 **CANLI DURUM:** Öğrenci şu an **{sinav_adi}** ({soru_sayisi} Soru) sınavını çözüyor!{gecen_metin}")

def veli_takip_ekranini_ciz():
    canli_sinav_uyarisini_goster()
    st.header("📊 Öğrenci Performans, Süre ve Soru Cevap Takibi")

    kategori_ilerleme_kartlarini_ciz()
    st.divider()

    tum_sonuclar = db.tum_sinav_sonuclarini_getir()

    if not tum_sonuclar:
        st.info("Öğrenci henüz hiçbir sınav veya ödev tamamlamadı. İlk sınav çözüldüğünde tüm süre, puan ve cevap detayları burada görünecektir.")
        return

    toplam_test = len(tum_sonuclar)
    toplam_soru = sum(r[3] for r in tum_sonuclar)
    toplam_dogru = sum(r[4] for r in tum_sonuclar)
    toplam_sure_sn = sum(r[8] or 0 for r in tum_sonuclar)
    genel_ort = round((toplam_dogru / toplam_soru) * 100, 1) if toplam_soru > 0 else 0
    soru_basi_sn = round(toplam_sure_sn / toplam_soru, 1) if toplam_soru > 0 else 0

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("🎯 Genel Başarı Ortalaması", f"{genel_ort} / 100")
    m2.metric("📝 Çözülen Sınav / Ödev", f"{toplam_test} Adet ({toplam_soru} Soru)")
    m3.metric("⏱️ Toplam Çalışma Süresi", sure_formatla(toplam_sure_sn))
    m4.metric("⚡ Soru Başına Ortalama Süre", f"{soru_basi_sn} sn")

    st.divider()
    tab_ozet, tab_soru_detay = st.tabs(["📈 Ders Başarıları & Sınav Listesi", "🔍 Sınav Bazlı Soru & Cevap İnceleme"])

    with tab_ozet:
        st.subheader("📚 Ders Bazlı Genel Başarı Durumu")
        ders_analiz = {d: {"dogru": 0, "toplam": 0} for d in DERSLER}
        for r in tum_sonuclar:
            detay = json.loads(r[7])
            for d_ad, v in detay.items():
                if d_ad in ders_analiz:
                    ders_analiz[d_ad]["dogru"] += v["dogru"]
                    ders_analiz[d_ad]["toplam"] += v["toplam"]

        ders_tablo = []
        grafik_veri = []
        for d in DERSLER:
            dg = ders_analiz[d]["dogru"]
            tp = ders_analiz[d]["toplam"]
            yn = tp - dg
            yuzde = round((dg / tp) * 100, 1) if tp > 0 else 0
            ders_tablo.append({
                "Ders": d,
                "Çözülen Soru": tp,
                "Doğru": dg,
                "Yanlış / Boş": yn,
                "Başarı Yüzdesi": f"%{yuzde}" if tp > 0 else "-"
            })
            if tp > 0:
                grafik_veri.append({"Ders": d, "Başarı Puanı": yuzde})

        col_tbl, col_grf = st.columns([3, 2])
        with col_tbl:
            st.dataframe(pd.DataFrame(ders_tablo), use_container_width=True, hide_index=True)
        with col_grf:
            if grafik_veri:
                st.bar_chart(pd.DataFrame(grafik_veri).set_index("Ders"))

        st.subheader("🗓️ Tamamlanan Tüm Sınavlar ve Süreleri")
        ozet_liste = []
        for r in tum_sonuclar:
            r_id, r_ad, r_hafta, r_top, r_dog, r_yan, r_puan, r_det, r_sure, r_cev, r_supheli, r_neden, r_tar = r
            ort_soru_suresi = f"{round(r_sure / r_top, 1)} sn" if (r_sure and r_top > 0) else "-"
            durum_etiketi = f"⚠️ Şüpheli ({r_neden})" if r_supheli else "✅ Normal"
            ozet_liste.append({
                "Tarih": str(r_tar)[:16],
                "Sınav / Ödev Adı": r_ad,
                "Hafta / Dönem": r_hafta,
                "Durum": durum_etiketi,
                "Doğru / Soru": f"{r_dog} / {r_top}",
                "Harcanan Süre": sure_formatla(r_sure),
                "Soru Başı": ort_soru_suresi,
                "Puan": f"{r_puan} / 100"
            })
        st.dataframe(pd.DataFrame(ozet_liste), use_container_width=True, hide_index=True)

    with tab_soru_detay:
        st.subheader("🔍 Çocuğunuzun Verdiği Cevapları Tek Tek İnceleyin")
        sinav_secenekleri = {
            f"{'⚠️ ' if r[10] else ''}[{str(r[12])[:16]}] {r[1]} — Puan: {r[6]} | Süre: {sure_formatla(r[8])}": r
            for r in tum_sonuclar
        }
        secilen_etiket = st.selectbox("İncelemek İstediğiniz Sınavı Seçin:", list(sinav_secenekleri.keys()))
        secilen_kayit = sinav_secenekleri[secilen_etiket]

        s_id, s_ad, s_hafta, s_top, s_dog, s_yan, s_puan, s_det, s_sure, s_cev_json, s_supheli, s_neden, s_tar = secilen_kayit

        if s_supheli:
            st.warning(f"⚠️ **Dikkat (Hızlı/Desen Uyarısı):** {s_neden}")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Alınan Puan", f"{s_puan} / 100")
        c2.metric("Doğru / Toplam", f"{s_dog} / {s_top}")
        c3.metric("Yanlış / Boş", f"{s_yan}")
        c4.metric("Sınav Süresi", sure_formatla(s_sure))

        st.divider()
        cevap_listesi = json.loads(s_cev_json) if s_cev_json else []
        if not cevap_listesi:
            st.warning("Bu sınav için soru bazlı cevap detayı kaydedilmemiş.")
        else:
            sadece_hatalar = st.checkbox("Sadece Yanlış ve Boş Bırakılan Soruları Göster", value=False)
            for item in cevap_listesi:
                durum = item.get("durum", "")
                if sadece_hatalar and durum == "Doğru":
                    continue
                ikon = "✅" if durum == "Doğru" else ("⚪" if durum == "Boş" else "❌")
                with st.expander(f"{ikon} Soru {item.get('soru_no')} [{item.get('ders')}] — Durum: {durum} | Öğrenci Cevabı: {item.get('verilen')}", expanded=(durum != "Doğru")):
                    st.write(f"**Soru:** {item.get('soru')}")
                    col_v, col_d = st.columns(2)
                    with col_v:
                        if durum == "Doğru":
                            st.success(f"**Çocuğunuzun Cevabı:** {item.get('verilen')}")
                        else:
                            st.error(f"**Çocuğunuzun Cevabı:** {item.get('verilen')}")
                    with col_d:
                        st.info(f"**Doğru Cevap:** {item.get('dogru')}")

def hafta_secici_bileseni(key_prefix="multi"):
    simdi = datetime.now()
    mevcut_yil = simdi.year
    mevcut_hafta = simdi.isocalendar()[1]

    secim_turu = st.radio(
        "Dönem / Hafta Belirleme Şekli:",
        ["📅 Hafta Seç (1 - 52. Hafta)", "🏷️ Özel Dönem / Sınav Adı Yaz"],
        horizontal=True,
        key=f"{key_prefix}_tur"
    )

    if secim_turu == "📅 Hafta Seç (1 - 52. Hafta)":
        c_yil, c_haf = st.columns(2)
        with c_yil:
            yillar = [mevcut_yil - 1, mevcut_yil, mevcut_yil + 1]
            secilen_yil = st.selectbox("Yıl:", yillar, index=1, key=f"{key_prefix}_yil")
        with c_haf:
            hafta_listesi = [f"{i:02d}. Hafta" for i in range(1, 53)]
            varsayilan_idx = min(max(mevcut_hafta - 1, 0), 51)
            secilen_hafta = st.selectbox("Hafta Seçin (Geçmiş veya Güncel):", hafta_listesi, index=varsayilan_idx, key=f"{key_prefix}_haf")
        return f"{secilen_yil} - {secilen_hafta}"
    else:
        return st.text_input(
            "Özel Dönem / Sınav Adı:",
            placeholder="Örn: 1. Dönem 2. Ara Değerlendirme",
            key=f"{key_prefix}_ozel"
        ).strip()

def coklu_odev_yukleme_ekranini_ciz(api_key):
    canli_sinav_uyarisini_goster()
    st.header("📸 Tek Ekranda Tüm Derslerin Ödev ve Sınavlarını Yükle")
    st.write("Aynı hafta veya geçmiş haftalara ait dersleri toplu yükleyebilirsiniz; sistem her dersi otomatik olarak **ayrı bir test paketi** halinde kaydeder.")

    col_k, col_h = st.columns([1, 2])
    with col_k:
        kategori = st.selectbox("Kategori Seçin:", KATEGORILER)
    with col_h:
        hafta = hafta_secici_bileseni("coklu")

    st.divider()

    ders_girdileri = {}
    for d in DERSLER:
        with st.expander(f"📘 {d} Sayfaları (Yüklemek için tıklayın)", expanded=(d in ["Matematik", "Türkçe", "Sosyal Bilgiler"])):
            c_sayi, c_konu, c_dosya = st.columns([1, 2, 3])
            with c_sayi:
                adet = st.number_input(f"{d} Soru Adedi:", min_value=0, max_value=50, value=0, key=f"multi_sayi_{d}")
            with c_konu:
                konu = st.text_input(f"Test / Konu Adı (Opsiyonel):", placeholder="Örn: Kesirler Testi", key=f"multi_konu_{d}")
            with c_dosya:
                dosyalar = st.file_uploader(f"{d} Fotoğraflarını Seçin:", type=["jpg", "jpeg", "png"], accept_multiple_files=True, key=f"multi_file_{d}")
            ders_girdileri[d] = {"adet": adet, "konu": konu.strip(), "dosyalar": dosyalar}

    toplam_yuklenen_ders = sum(1 for d, v in ders_girdileri.items() if v["dosyalar"] and v["adet"] > 0)

    if st.button("🚀 Yüklenen Tüm Dersleri Oku ve Test Paketlerine Ayır", type="primary"):
        if not api_key:
            st.error("Lütfen Google Gemini API Anahtarınızı girin!")
        elif not hafta:
            st.warning("Lütfen geçerli bir hafta veya dönem adı belirleyin!")
        elif toplam_yuklenen_ders == 0:
            st.warning("Lütfen en az bir ders için hem soru adedi girin hem de fotoğraf yükleyin!")
        else:
            tum_okunan_sorular = []
            ders_raporlari = {}
            aktif_dersler = {d: v for d, v in ders_girdileri.items() if v["dosyalar"] and v["adet"] > 0}
            toplam_sayfa = sum(len(v["dosyalar"]) for v in aktif_dersler.values())
            toplam_hedef_soru = sum(v["adet"] for v in aktif_dersler.values())
            baslangic_t = time.time()

            paralel_bolen = min(4, len(aktif_dersler))
            ilk_tahmini_sn = max(8, int(((toplam_sayfa * 4.5) + (toplam_hedef_soru * 0.7)) / paralel_bolen))

            with st.status(f"🤖 Yapay Zeka {len(aktif_dersler)} ders ({toplam_sayfa} sayfa | Toplam {toplam_hedef_soru} soru hedefi) okuyor...", expanded=True) as durum_kutusu:
                ilerleme_cubugu = st.progress(5, text="⏳ Fotoğraflar sıkıştırılıyor ve yapay zekaya gönderiliyor...")
                canli_durum_alani = st.empty()
                islenen_sayisi = 0
                cikarilan_toplam_soru = 0

                def _tek_ders_isle(ders_adi, veri_dict):
                    t0 = time.time()
                    sonuc = ai_helper.ders_sayfalarini_oku_ve_coz(api_key, ders_adi, veri_dict["dosyalar"], veri_dict["adet"])
                    gecen = time.time() - t0
                    return ders_adi, veri_dict, sonuc, gecen

                with ThreadPoolExecutor(max_workers=paralel_bolen) as executor:
                    gorevler = {
                        executor.submit(_tek_ders_isle, d, veri): d
                        for d, veri in aktif_dersler.items()
                    }
                    bekleyenler = set(gorevler.keys())

                    while bekleyenler:
                        gecen_toplam_sn = int(time.time() - baslangic_t)
                        kalan_dersler = [gorevler[f] for f in bekleyenler]

                        if islenen_sayisi > 0:
                            ders_basi_ort_sn = gecen_toplam_sn / islenen_sayisi
                            kalan_tahmini_sn = max(2, int(ders_basi_ort_sn * (len(bekleyenler) / paralel_bolen)))
                        else:
                            kalan_tahmini_sn = max(3, ilk_tahmini_sn - gecen_toplam_sn)

                        tahmini_bitis_saat = (datetime.now() + timedelta(seconds=kalan_tahmini_sn)).strftime("%H:%M:%S")
                        gecen_metin = sure_formatla(gecen_toplam_sn)
                        kalan_metin = sure_formatla(kalan_tahmini_sn)

                        toplam_tahmini_butun = max(gecen_toplam_sn + kalan_tahmini_sn, 1)
                        tahmini_yuzde = min(95, max(5, int((gecen_toplam_sn / toplam_tahmini_butun) * 100)))

                        ilerleme_cubugu.progress(
                            tahmini_yuzde,
                            text=f"⏱️ Geçen: {gecen_metin} | ⏳ Kalan: ~{kalan_metin} (Tahmini Bitiş: {tahmini_bitis_saat}) | 🎯 Soru: {cikarilan_toplam_soru}/{toplam_hedef_soru}"
                        )
                        canli_durum_alani.info(
                            f"🔄 **Okunuyor:** {', '.join(kalan_dersler)}\n\n"
                            f"⏱️ **Geçen Süre:** {gecen_metin} | 🏁 **Tahmini Bitiş Saati:** `{tahmini_bitis_saat}` (*Kalan ~{kalan_metin}*) | 📊 **Tamamlanan Soru:** {cikarilan_toplam_soru} / {toplam_hedef_soru}"
                        )

                        tamamlananlar = [f for f in bekleyenler if f.done()]
                        for future in tamamlananlar:
                            bekleyenler.remove(future)
                            d_ad = gorevler[future]
                            islenen_sayisi += 1
                            try:
                                _, veri, sonuc, gecen_sn = future.result()
                                bulunanlar = sonuc.get("sorular", [])
                                bulunan_adet = len(bulunanlar)
                                beklenen_adet = veri["adet"]
                                cikarilan_toplam_soru += bulunan_adet
                                ders_sure_metin = sure_formatla(int(round(gecen_sn)))

                                for s in bulunanlar:
                                    s["ders"] = d_ad
                                    s["konu_basligi"] = veri["konu"]
                                    tum_okunan_sorular.append(s)

                                ders_raporlari[d_ad] = {
                                    "beklenen": beklenen_adet,
                                    "bulunan": bulunan_adet,
                                    "konu": veri["konu"],
                                    "not": sonuc.get("okunamayan_notu", "")
                                }

                                if bulunan_adet == beklenen_adet:
                                    st.write(f"✅ **{d_ad}** tamamlandı — Belirtilen **{beklenen_adet}** sorunun **{bulunan_adet}** tanesi eksiksiz çıkarıldı (*{ders_sure_metin}*)")
                                else:
                                    fark = beklenen_adet - bulunan_adet
                                    durum_notu = f"{fark} soru eksik" if fark > 0 else f"{abs(fark)} fazla soru bulundu"
                                    st.warning(f"⚠️ **{d_ad}** tamamlandı — Belirtilen **{beklenen_adet}** sorudan **{bulunan_adet}** tanesi çıkarıldı (**{durum_notu}**) | *{ders_sure_metin}*")
                            except Exception as e:
                                st.error(f"❌ **{d_ad}** işlenirken hata oluştu: {e}")

                        if bekleyenler:
                            time.sleep(0.4)

                canli_durum_alani.empty()
                toplam_gecen_metin = sure_formatla(int(round(time.time() - baslangic_t)))
                bitis_saat_gercek = datetime.now().strftime("%H:%M:%S")
                ilerleme_cubugu.progress(100, text=f"✅ %100 Tamamlandı! Toplam Süre: {toplam_gecen_metin} | Çıkarılan Soru: {cikarilan_toplam_soru} / {toplam_hedef_soru}")
                durum_kutusu.update(
                    label=f"🎉 İşlem {toplam_gecen_metin} içinde tamamlandı (Bitiş: {bitis_saat_gercek}) — Belirtilen {toplam_hedef_soru} sorudan {cikarilan_toplam_soru} tanesi çıkarıldı!",
                    state="complete",
                    expanded=True
                )

            if tum_okunan_sorular:
                st.session_state["coklu_analiz_sorular"] = tum_okunan_sorular
                st.session_state["coklu_ders_raporlari"] = ders_raporlari
                st.session_state["secili_kategori"] = kategori
                st.session_state["secili_hafta"] = hafta

    if "coklu_analiz_sorular" in st.session_state:
        tum_sorular = st.session_state["coklu_analiz_sorular"]
        raporlar = st.session_state["coklu_ders_raporlari"]

        st.divider()
        toplam_beklenen_rapor = sum(r["beklenen"] for r in raporlar.values())
        toplam_bulunan_rapor = sum(r["bulunan"] for r in raporlar.values())
        st.subheader(f"📋 Soru Tamamlanma & Test Paketleri Raporu ({st.session_state['secili_hafta']}) — Toplam: {toplam_bulunan_rapor} / {toplam_beklenen_rapor} Soru")

        r_cols = st.columns(len(raporlar))
        for idx, (d_ad, r_veri) in enumerate(raporlar.items()):
            bek = r_veri["beklenen"]
            bul = r_veri["bulunan"]
            etiket = f"{d_ad} ({r_veri['konu']})" if r_veri.get("konu") else d_ad
            with r_cols[idx]:
                if bek == bul and not r_veri["not"]:
                    st.metric(label=etiket, value=f"{bul} / {bek} Soru", delta="✅ Tamamı Çıkarıldı (%100)", delta_color="normal")
                else:
                    fark = bul - bek
                    fark_yazi = f"⚠️ {abs(fark)} Soru Eksik" if fark < 0 else f"ℹ️ +{fark} Fazla Soru"
                    st.metric(label=etiket, value=f"{bul} / {bek} Soru", delta=fark_yazi, delta_color="inverse")
            if r_veri["not"]:
                st.warning(f"**{d_ad} Uyarısı:** {r_veri['not']}")

        duzenlenmis_sorular = []
        cevap_secenekleri = ["A", "B", "C", "D"]

        for i, s in enumerate(tum_sorular):
            durum_ikonu = "✅" if s.get("okunabilir_mi", True) else "❌ (Kontrol Gerekli)"
            soru_metni_ham = s.get("soru_metni") or s.get("soru") or ""
            ham_tip = s.get("soru_tipi", "coktan_secmeli")
            if not s.get("sik_a") and not s.get("sik_b"):
                ham_tip = "klasik"

            tip_gorunum = "Çoktan Seçmeli" if ham_tip == "coktan_secmeli" else "Klasik (Yazılı Cevap)"

            with st.expander(f"Soru {i+1} [{s['ders']} | {tip_gorunum}] {durum_ikonu} - {soru_metni_ham[:45]}...", expanded=True):
                col_d1, col_d2, col_d3 = st.columns(3)
                with col_d1:
                    ders_index = DERSLER.index(s["ders"]) if s["ders"] in DERSLER else 0
                    yeni_ders = st.selectbox("Ders:", DERSLER, index=ders_index, key=f"m_ders_{i}")
                with col_d2:
                    yeni_konu = st.text_input("Test / Konu Adı:", value=s.get("konu_basligi", ""), key=f"m_konu_{i}")
                with col_d3:
                    yeni_tip_secim = st.selectbox("Soru Tipi:", ["Çoktan Seçmeli", "Klasik (Yazılı Cevap)"], index=0 if ham_tip == "coktan_secmeli" else 1, key=f"m_tip_{i}")
                    yeni_tip = "coktan_secmeli" if yeni_tip_secim == "Çoktan Seçmeli" else "klasik"

                yeni_soru = st.text_area("Soru ve Varsa Okuma Metni:", value=soru_metni_ham, key=f"m_soru_{i}", height=130)
                ham_cevap = str(s.get("dogru_cevap") or s.get("cevap") or "").strip()

                if yeni_tip == "coktan_secmeli":
                    c1, c2 = st.columns(2)
                    with c1:
                        yeni_a = st.text_input("A Şıkkı:", value=s.get("sik_a", ""), key=f"m_a_{i}")
                        yeni_b = st.text_input("B Şıkkı:", value=s.get("sik_b", ""), key=f"m_b_{i}")
                    with c2:
                        yeni_c = st.text_input("C Şıkkı:", value=s.get("sik_c", ""), key=f"m_c_{i}")
                        yeni_d = st.text_input("D Şıkkı:", value=s.get("sik_d", ""), key=f"m_d_{i}")

                    mevcut_cevap = ham_cevap.upper()[:1] if ham_cevap else "A"
                    varsayilan_index = cevap_secenekleri.index(mevcut_cevap) if mevcut_cevap in cevap_secenekleri else 0
                    yeni_cevap = st.selectbox("Doğru Cevap Şıkkı:", cevap_secenekleri, index=varsayilan_index, key=f"m_cevap_{i}")
                else:
                    yeni_a, yeni_b, yeni_c, yeni_d = "", "", "", ""
                    yeni_cevap = st.text_input("Doğru Yazılı Cevap:", value=ham_cevap, key=f"m_klasik_cevap_{i}")

                yeni_aciklama = st.text_area("5. Sınıf Çözüm Açıklaması:", value=s.get("aciklama", ""), key=f"m_aciklama_{i}", height=110)

                duzenlenmis_sorular.append({
                    "ders": yeni_ders,
                    "konu_basligi": yeni_konu.strip(),
                    "soru_tipi": yeni_tip,
                    "soru_metni": yeni_soru,
                    "sik_a": yeni_a,
                    "sik_b": yeni_b,
                    "sik_c": yeni_c,
                    "sik_d": yeni_d,
                    "dogru_cevap": yeni_cevap,
                    "aciklama": yeni_aciklama
                })

        if st.button("💾 Tüm Test Paketlerini Kaydet", type="primary"):
            for ds in duzenlenmis_sorular:
                db.soru_ekle(
                    st.session_state["secili_kategori"],
                    st.session_state["secili_hafta"],
                    ds["ders"],
                    ds["soru_tipi"],
                    ds["soru_metni"],
                    ds["sik_a"],
                    ds["sik_b"],
                    ds["sik_c"],
                    ds["sik_d"],
                    ds["dogru_cevap"],
                    ds["aciklama"],
                    ds["konu_basligi"]
                )
            st.balloons()
            st.success(f"Toplam {len(duzenlenmis_sorular)} soru '{st.session_state['secili_hafta']}' için ders bazlı test paketleri halinde kaydedildi!")
            del st.session_state["coklu_analiz_sorular"]

def manuel_soru_ekleme_ekranini_ciz():
    canli_sinav_uyarisini_goster()
    st.header("✍️ Manuel Soru Ekle")
    m_tip_secim = st.radio("Soru Tipi Seçin:", ["Çoktan Seçmeli (Şıklı)", "Klasik (Yazılı Cevap / Boşluk Doldurma)"], horizontal=True)
    m_tip = "coktan_secmeli" if m_tip_secim == "Çoktan Seçmeli (Şıklı)" else "klasik"

    m_hafta = hafta_secici_bileseni("manuel")

    with st.form("manuel_form", clear_on_submit=True):
        col_k, col_d, col_ko = st.columns(3)
        with col_k:
            m_kategori = st.selectbox("Kategori:", KATEGORILER)
        with col_d:
            m_ders = st.selectbox("Ders:", DERSLER)
        with col_ko:
            m_konu = st.text_input("Test / Konu Adı (Opsiyonel):", placeholder="Örn: Kesirler")

        m_soru = st.text_area("Soru ve Varsa Okuma Metni:")

        if m_tip == "coktan_secmeli":
            c1, c2 = st.columns(2)
            with c1:
                m_a = st.text_input("A Şıkkı:")
                m_b = st.text_input("B Şıkkı:")
            with c2:
                m_c = st.text_input("C Şıkkı:")
                m_d = st.text_input("D Şıkkı:")
            m_cevap = st.selectbox("Doğru Cevap:", ["A", "B", "C", "D"])
        else:
            m_a, m_b, m_c, m_d = "", "", "", ""
            m_cevap = st.text_input("Doğru Yazılı Cevap:")

        m_aciklama = st.text_area("Çözüm Açıklaması (5. Sınıf Seviyesinde):")

        if st.form_submit_button("Soruyu Kaydet"):
            if m_soru and m_cevap and m_hafta:
                db.soru_ekle(m_kategori, m_hafta, m_ders, m_tip, m_soru, m_a, m_b, m_c, m_d, m_cevap, m_aciklama, m_konu)
                st.success("Soru manuel olarak Supabase soru bankasına kaydedildi!")
            else:
                st.error("Lütfen hafta/dönem, soru metni ve doğru cevabı doldurun.")
def ozel_test_hazirlama_ekranini_ciz():
    canli_sinav_uyarisini_goster()
    st.header("🎯 Soru Bankasından Karışık Özel Test Hazırla")

    tum_sorular = db.sorulari_filtrele()

    if not tum_sorular:
        st.warning("Soru bankasında henüz hiç soru yok.")
        return

    test_adi = st.text_input("Test / Deneme Adı:", placeholder="Örn: Hafta Sonu Karma Deneme 1")
    tab1, tab2 = st.tabs(["☑️ Tek Tek Seçerek Hazırla", "🎲 Otomatik Rastgele Karma Oluştur"])

    with tab1:
        f1, f2, f3 = st.columns(3)
        with f1:
            t_kat = st.selectbox("Kategori:", ["Tümü"] + KATEGORILER, key="t_kat")
        with f2:
            hafta_listesi = ["Tümü"] + sorted(list(set(s[2] for s in tum_sorular if s[2])), reverse=True)
            t_hafta = st.selectbox("Hafta:", hafta_listesi, key="t_hafta")
        with f3:
            t_ders = st.selectbox("Ders:", ["Tümü"] + DERSLER, key="t_ders")

        secilen_idler = []
        for s in tum_sorular:
            s_id, s_kat, s_hafta, s_ders, s_tip, s_metin, *_ = s
            if (t_kat == "Tümü" or s_kat == t_kat) and (t_hafta == "Tümü" or s_hafta == t_hafta) and (t_ders == "Tümü" or s_ders == t_ders):
                if st.checkbox(f"**#{s_id}** [{s_hafta} | {s_kat} | {s_ders}] - {s_metin[:80]}...", key=f"chk_{s_id}"):
                    secilen_idler.append(int(s_id))

        st.info(f"Seçili soru sayısı: **{len(secilen_idler)}**")
        if st.button("💾 Seçili Sorularla Testi Kaydet", type="primary"):
            if not test_adi or not secilen_idler:
                st.error("Lütfen test adını yazın ve en az 1 soru seçin!")
            else:
                db.ozel_test_ekle(test_adi, secilen_idler)
                st.balloons()
                st.success(f"'{test_adi}' adlı özel test kaydedildi!")

    with tab2:
        oto_kat = st.selectbox("Kaynak Kategori:", ["Tümü"] + KATEGORILER, key="oto_kat")
        oto_cols = st.columns(4)
        istenen_adetler = {}
        for idx, d in enumerate(DERSLER):
            mevcut_adet = len([s for s in tum_sorular if s[3] == d and (oto_kat == "Tümü" or s[1] == oto_kat)])
            with oto_cols[idx % 4]:
                istenen_adetler[d] = st.number_input(f"{d} (Max {mevcut_adet}):", min_value=0, max_value=mevcut_adet, value=0, key=f"oto_{d}")

        if st.button("🎲 Rastgele Karma Testi Oluştur ve Kaydet", type="primary"):
            if not test_adi or sum(istenen_adetler.values()) == 0:
                st.error("Lütfen test adını yazın ve en az 1 dersten soru adedi seçin!")
            else:
                rastgele_idler = []
                for d, adet in istenen_adetler.items():
                    if adet > 0:
                        uygun_sorular = [int(s[0]) for s in tum_sorular if s[3] == d and (oto_kat == "Tümü" or s[1] == oto_kat)]
                        rastgele_idler.extend(random.sample(uygun_sorular, adet))

                db.ozel_test_ekle(test_adi, rastgele_idler)
                st.balloons()
                st.success(f"'{test_adi}' adlı karma test ({len(rastgele_idler)} soru) oluşturuldu!")

def soru_bankasi_ekranini_ciz():
    canli_sinav_uyarisini_goster()
    st.header("📚 Test Paketleri Yönetimi, Düzenleme ve Arşiv")

    sekme_paket, sekme_yonetim = st.tabs(["📦 Test Paketlerini Düzenle & Soru Ekle", "🧹 Toplu Sil & Bankayı Temizle"])

    with sekme_paket:
        paketler = db.haftalik_gruplari_getir()
        if not paketler:
            st.info("Soru bankasında henüz kayıtlı bir test paketi bulunmuyor.")
        else:
            hafta_secenekleri = sorted(list(set(p[0] for p in paketler if p[0])), reverse=True)
            secili_hafta = st.selectbox("1️⃣ Önce Hafta / Dönem Seçin:", hafta_secenekleri)

            haftanin_paketleri = [p for p in paketler if p[0] == secili_hafta]
            paket_sozlugu = {}
            for p_haf, p_kat, p_ders, p_konu, p_adet in haftanin_paketleri:
                konu_ek = f" — {p_konu}" if p_konu else ""
                etiket = f"📘 {p_ders}{konu_ek} [{p_kat}] ({p_adet} Soru)"
                paket_sozlugu[etiket] = (p_haf, p_kat, p_ders, p_konu)

            secili_paket_etiket = st.selectbox("2️⃣ Düzenlemek İstediğiniz Ders Test Paketini Seçin:", list(paket_sozlugu.keys()))
            sec_haf, sec_kat, sec_ders, sec_konu = paket_sozlugu[secili_paket_etiket]

            col_bilgi, col_sil_paket = st.columns([3, 1])
            with col_bilgi:
                st.subheader(f"{sec_ders} {f'({sec_konu})' if sec_konu else ''} — {sec_haf}")
            with col_sil_paket:
                if st.button("🗑️ Sadece Bu Test Paketini Sil", type="secondary"):
                    silinen = db.toplu_paket_sil(sec_haf, sec_kat, sec_ders, sec_konu)
                    st.success(f"Bu test paketine ait {silinen} soru silindi!")
                    time.sleep(0.6)
                    st.rerun()

            kayitlar = db.sorulari_filtrele(sec_kat, sec_haf, sec_ders, sec_konu)

            for sira, k in enumerate(kayitlar, start=1):
                k_id, k_kat, k_hafta, k_ders, k_tip, k_metin, k_a, k_b, k_c, k_d, k_dogru, k_acik, k_konu = k
                tip_etiket = "Şıklı" if k_tip == "coktan_secmeli" else "Klasik"

                with st.expander(f"Soru {sira} (#{k_id} | {tip_etiket}): {k_metin[:60]}..."):
                    with st.form(key=f"duzenle_form_{k_id}"):
                        col_u1, col_u2, col_u3, col_u4 = st.columns(4)
                        with col_u1:
                            kat_idx = KATEGORILER.index(k_kat) if k_kat in KATEGORILER else 0
                            yeni_kat = st.selectbox("Kategori:", KATEGORILER, index=kat_idx)
                        with col_u2:
                            yeni_hafta = st.text_input("Hafta:", value=k_hafta)
                        with col_u3:
                            ders_idx = DERSLER.index(k_ders) if k_ders in DERSLER else 0
                            yeni_ders = st.selectbox("Ders:", DERSLER, index=ders_idx)
                        with col_u4:
                            yeni_konu = st.text_input("Test / Konu Adı:", value=k_konu)

                        yeni_metin = st.text_area("Soru ve Varsa Okuma Metni:", value=k_metin, height=130)

                        if k_tip == "coktan_secmeli":
                            c1, c2 = st.columns(2)
                            with c1:
                                yeni_a = st.text_input("A Şıkkı:", value=k_a or "")
                                yeni_b = st.text_input("B Şıkkı:", value=k_b or "")
                            with c2:
                                yeni_c = st.text_input("C Şıkkı:", value=k_c or "")
                                yeni_d = st.text_input("D Şıkkı:", value=k_d or "")

                            secenekler = ["A", "B", "C", "D"]
                            cevap_harf = str(k_dogru).strip().upper()[:1]
                            c_idx = secenekler.index(cevap_harf) if cevap_harf in secenekler else 0
                            yeni_dogru = st.selectbox("Doğru Cevap:", secenekler, index=c_idx)
                        else:
                            yeni_a, yeni_b, yeni_c, yeni_d = "", "", "", ""
                            yeni_dogru = st.text_input("Doğru Yazılı Cevap:", value=k_dogru or "")

                        yeni_acik = st.text_area("5. Sınıf Çözüm Açıklaması:", value=k_acik or "", height=110)

                        if st.form_submit_button("💾 Değişiklikleri Kaydet", type="primary"):
                            db.soru_guncelle(k_id, yeni_kat, yeni_hafta, yeni_ders, yeni_metin, yeni_a, yeni_b, yeni_c, yeni_d, yeni_dogru, yeni_acik, yeni_konu)
                            st.success(f"✅ Soru {sira} (#{k_id}) başarıyla güncellendi!")
                            time.sleep(0.5)
                            st.rerun()

                    if st.button(f"🗑️ Soru {sira} (#{k_id}) Sil", key=f"tek_sil_{k_id}"):
                        db.soru_sil(k_id)
                        st.success(f"Soru #{k_id} silindi!")
                        time.sleep(0.5)
                        st.rerun()

            st.divider()
            with st.expander(f"➕ Bu Test Paketine ({sec_ders}) Yeni Soru Ekle"):
                ek_tip_sec = st.radio("Eklenecek Soru Tipi:", ["Çoktan Seçmeli", "Klasik"], horizontal=True, key="paket_ek_tip")
                ek_tip = "coktan_secmeli" if ek_tip_sec == "Çoktan Seçmeli" else "klasik"
                with st.form("pakete_soru_ekle_form", clear_on_submit=True):
                    ek_metin = st.text_area("Soru Metni:")
                    if ek_tip == "coktan_secmeli":
                        ec1, ec2 = st.columns(2)
                        with ec1:
                            ek_a = st.text_input("A Şıkkı:")
                            ek_b = st.text_input("B Şıkkı:")
                        with ec2:
                            ek_c = st.text_input("C Şıkkı:")
                            ek_d = st.text_input("D Şıkkı:")
                        ek_cevap = st.selectbox("Doğru Cevap:", ["A", "B", "C", "D"])
                    else:
                        ek_a, ek_b, ek_c, ek_d = "", "", "", ""
                        ek_cevap = st.text_input("Doğru Yazılı Cevap:")
                    ek_acik = st.text_area("Çözüm Açıklaması:")

                    if st.form_submit_button("➕ Soruyu Bu Testin Sonuna Ekle", type="primary"):
                        if ek_metin and ek_cevap:
                            db.soru_ekle(sec_kat, sec_haf, sec_ders, ek_tip, ek_metin, ek_a, ek_b, ek_c, ek_d, ek_cevap, ek_acik, sec_konu)
                            st.success("Yeni soru test paketine eklendi!")
                            time.sleep(0.5)
                            st.rerun()
                        else:
                            st.error("Lütfen soru metni ve doğru cevabı girin.")

    with sekme_yonetim:
        st.subheader("📅 Tüm Haftalık Paketi Toplu Sil")
        hafta_gruplari = db.hafta_kategori_gruplari_getir()

        if not hafta_gruplari:
            st.info("Silinecek haftalık ödev veya sınav kaydı bulunmuyor.")
        else:
            secenek_sozlugu = {f"{h[0]} — {h[1]} ({h[2]} Soru)": (h[0], h[1]) for h in hafta_gruplari}
            silinecek_secim = st.selectbox("Silmek İstediğiniz Haftayı Seçin:", list(secenek_sozlugu.keys()))

            if st.button("🗑️ Seçili Haftanın Tüm Sorularını Sil", type="primary"):
                sil_hafta, sil_kat = secenek_sozlugu[silinecek_secim]
                silinen_adet = db.toplu_paket_sil(sil_hafta, sil_kat)
                st.success(f"✅ '{sil_hafta} ({sil_kat})' paketine ait {silinen_adet} soru silindi!")
                time.sleep(0.8)
                st.rerun()

        st.divider()

        st.subheader("🎯 Hazırlanan Özel Testleri Sil")
        ozel_test_listesi = db.ozel_testleri_getir()
        if not ozel_test_listesi:
            st.info("Kayıtlı özel test bulunmuyor.")
        else:
            test_sozlugu = {f"{t[1]} ({len(json.loads(t[2]))} Soru)": t[0] for t in ozel_test_listesi}
            silinecek_test = st.selectbox("Silmek İstediğiniz Özel Testi Seçin:", list(test_sozlugu.keys()))
            if st.button("🗑️ Seçili Özel Testi Sil"):
                db.ozel_test_sil(test_sozlugu[silinecek_test])
                st.success("Özel test başarıyla silindi!")
                time.sleep(0.5)
                st.rerun()

        st.divider()

        st.subheader("⚠️ Soru Bankasını Tamamen Temizle / Sıfırla")
        st.error("Dikkat: Bu işlem soru bankasındaki **tüm soruları**, **hazırlanan özel testleri** ve **hata havuzunu** kalıcı olarak siler.")

        gecmisi_de_sil = st.checkbox("Öğrencinin geçmiş sınav puanlarını, yıldız ve ödül geçmişini de sıfırla", value=False)
        onay_kutusu = st.checkbox("Eminim, soru bankasındaki tüm verileri kalıcı olarak silmek istiyorum.")

        if st.button("🚨 Soru Bankasını Komple Temizle", type="primary", disabled=not onay_kutusu):
            db.veritabanini_temizle(gecmisi_de_sil)
            st.success("🧹 Soru bankası tamamen temizlendi!")
            time.sleep(1)
            st.rerun()

def veli_odul_yonetimi_ciz():
    canli_sinav_uyarisini_goster()
    st.header("🎁 Ödül Dükkanı Yönetimi ve Öğrenci Ödül Talepleri")

    with st.expander("⭐ Öğrenciye Doğrudan Bonus / Motivasyon Yıldızı Yükle", expanded=True):
        with st.form("bonus_yildiz_form", clear_on_submit=True):
            c_y1, c_y2 = st.columns([1, 3])
            with c_y1:
                bonus_miktar = st.number_input("Yüklenecek Yıldız (⭐):", min_value=10, max_value=5000, value=50, step=10)
            with c_y2:
                bonus_neden = st.text_input("Hediye Notu:", value="Hoş geldin motivasyon hediyesi! 🚀")
            if st.form_submit_button("🌟 Yıldızları Öğrenci Hesabına Yükle", type="primary"):
                db.bonus_yildiz_ekle(bonus_miktar, bonus_neden)
                st.balloons()
                st.success(f"🎉 Öğrenci hesabına **{bonus_miktar} ⭐** eklendi!")
                time.sleep(0.6)
                st.rerun()

        gecmis_bonus = db.bonus_yildiz_gecmisi_getir()
        if gecmis_bonus:
            st.caption("Son Gönderilen Motivasyon Yıldızları:")
            for _, b_mik, b_acik, b_tar in gecmis_bonus[:5]:
                st.write(f"• **+{b_mik} ⭐** — {b_acik} *({str(b_tar)[:16]})*")

    st.divider()

    tab_talepler, tab_odul_ekle = st.tabs(["📬 Gelen Ödül Talepleri", "➕ Ödül Tanımla & Düzenle"])

    with tab_talepler:
        talepler = db.odul_taleplerini_getir()
        if not talepler:
            st.info("Öğrenci henüz bir ödül talebinde bulunmadı.")
        else:
            for t_id, t_ad, t_yildiz, t_durum, t_tarih in talepler:
                with st.container(border=True):
                    c1, c2, c3 = st.columns([3, 2, 1])
                    with c1:
                        st.markdown(f"### 🎁 {t_ad}")
                        st.caption(f"Talep Tarihi: {str(t_tarih)[:16]} | Harcanan: **{t_yildiz} ⭐**")
                    with c2:
                        if t_durum == "Bekliyor":
                            st.warning("⏳ **Teslim Bekliyor**")
                        else:
                            st.success("✅ **Teslim Edildi**")
                    with c3:
                        if t_durum == "Bekliyor":
                            if st.button("✅ Teslim Ettim", key=f"teslim_{t_id}", type="primary"):
                                db.odul_teslim_edildi_isaretle(t_id)
                                st.success("Ödül teslim edildi olarak işaretlendi!")
                                time.sleep(0.5)
                                st.rerun()

    with tab_odul_ekle:
        st.subheader("🆕 Yeni Ödül Ekle")
        with st.form("yeni_odul_formu", clear_on_submit=True):
            col_o1, col_o2 = st.columns([3, 1])
            with col_o1:
                odul_adi = st.text_input("Ödül Adı:", placeholder="Örn: 🎮 45 Dakika Oyun Süresi")
            with col_o2:
                yildiz_bedeli = st.number_input("Yıldız Bedeli (⭐):", min_value=10, max_value=10000, value=200, step=10)
            odul_aciklama = st.text_input("Kısa Açıklama (Opsiyonel):", placeholder="Örn: Hafta sonu kullanılabilir.")

            if st.form_submit_button("💾 Ödülü Dükkana Ekle", type="primary"):
                if odul_adi.strip():
                    db.odul_ekle(odul_adi, yildiz_bedeli, odul_aciklama)
                    st.success("Yeni ödül öğrenci dükkanına eklendi!")
                    time.sleep(0.5)
                    st.rerun()
                else:
                    st.error("Lütfen ödül adını yazın.")

        st.divider()
        st.subheader("📋 Dükkandaki Mevcut Ödüller")
        mevcut_oduller = db.odulleri_getir(sadece_aktif=False)
        for o_id, o_ad, o_bedel, o_acik, _ in mevcut_oduller:
            with st.container(border=True):
                c1, c2 = st.columns([4, 1])
                with c1:
                    st.markdown(f"**{o_ad}** — `{o_bedel} ⭐`")
                    if o_acik:
                        st.caption(o_acik)
                with c2:
                    if st.button("🗑️ Sil", key=f"odul_sil_{o_id}"):
                        db.odul_sil(o_id)
                        st.rerun()

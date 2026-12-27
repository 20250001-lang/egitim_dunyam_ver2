import io
import json
import time
import re
from PIL import Image
from google import genai

def resim_hazirla(dosya):
    img = Image.open(dosya)
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    max_boyut = 1350
    if max(img.size) > max_boyut:
        img.thumbnail((max_boyut, max_boyut), Image.Resampling.LANCZOS)
    tampon = io.BytesIO()
    img.save(tampon, format="JPEG", quality=85, optimize=True)
    tampon.seek(0)
    return Image.open(tampon)

def aktif_modelleri_getir(client, yuksek_dogruluk=False):
    if yuksek_dogruluk:
        tercih_sirasi = [
            "gemini-3.8-flash",
            "gemini-3.6-flash",
            "gemini-3.5-flash",
            "gemini-3.1-pro-preview",
            "gemini-3.5-flash-lite",
        ]
    else:
        tercih_sirasi = [
            "gemini-3.5-flash-lite",
            "gemini-3.5-flash",
            "gemini-3.8-flash",
        ]

    yasakli_kelimeler = [
        "image", "vision", "embedding", "imagen", "veo", "aqa",
        "tts", "audio", "robotics", "computer", "omni", "live",
        "2.0", "2.5", "3.1-flash-lite"
    ]
    try:
        mevcutlar = []
        for m in client.models.list():
            ad = m.name.replace("models/", "")
            if "gemini" in ad and ("flash" in ad or "pro" in ad):
                if not any(x in ad for x in yasakli_kelimeler):
                    mevcutlar.append(ad)
        sirali = [m for m in tercih_sirasi if m in mevcutlar]
        digerleri = [m for m in mevcutlar if m not in sirali]
        sonuc = sirali + digerleri
        return sonuc[:4] if sonuc else tercih_sirasi
    except Exception:
        return tercih_sirasi

def json_temizle_ve_coz(metin):
    temiz = re.sub(r"^```(?:json)?\s*", "", metin.strip())
    temiz = re.sub(r"\s*```$", "", temiz.strip())
    veri = json.loads(temiz)

    for s in veri.get("sorular", []):
        if s.get("soru_tipi") == "coktan_secmeli":
            acik = s.get("aciklama", "")
            
            # 1. Açıklama metninde geçen tüm "cevap X", "X şıkkı", "şıkkı X" ifadelerini yakala (sonuncusu kesin sonuçtur)
            harf_eslesmeleri = re.findall(r"(?:cevap|şık|şıkkı|sonuç)[:\s\*]*([A-D])\b|\b([A-D])\s*şıkkı", acik, re.IGNORECASE)
            if harf_eslesmeleri:
                son_eslesme = harf_eslesmeleri[-1]
                bulunan_harf = (son_eslesme[0] or son_eslesme[1]).upper()
                if bulunan_harf in ["A", "B", "C", "D"]:
                    s["dogru_cevap"] = bulunan_harf

            # 2. Açıklamada "Bulunan Sayı: 90" yazıyorsa şıklardaki metinle birebir eşleştir
            sayi_eslesme = re.search(r"Bulunan\s+Sayı:\s*([^\n\r\.!\*]+)", acik, re.IGNORECASE)
            if sayi_eslesme:
                bulunan_deger = sayi_eslesme.group(1).strip()
                siklar = {
                    "A": str(s.get("sik_a", "")).strip(),
                    "B": str(s.get("sik_b", "")).strip(),
                    "C": str(s.get("sik_c", "")).strip(),
                    "D": str(s.get("sik_d", "")).strip(),
                }
                tam_eslesen = [harf for harf, metin_sik in siklar.items() if metin_sik == bulunan_deger]
                if len(tam_eslesen) == 1:
                    s["dogru_cevap"] = tam_eslesen[0]
    return veri

def yapay_zeka_ile_analiz_et(api_key, icerik, yuksek_dogruluk=False):
    istemciler = [
        genai.Client(api_key=api_key, http_options={"api_version": "v1"}),
        genai.Client(api_key=api_key),
    ]
    modeller = aktif_modelleri_getir(istemciler[1], yuksek_dogruluk=yuksek_dogruluk)
    son_hata = "Yanıt alınamadı."
    
    for client in istemciler:
        for model_adi in modeller:
            for deneme in range(2):
                try:
                    response = client.models.generate_content(
                        model=model_adi,
                        contents=icerik,
                        config={
                            "response_mime_type": "application/json",
                            "max_output_tokens": 8192,
                            "temperature": 0.0,
                        },
                    )
                    if response.text:
                        return json_temizle_ve_coz(response.text)
                    son_hata = f"{model_adi} boş yanıt döndürdü."
                except Exception as e:
                    son_hata = e
                    hata_str = str(e)
                    if "404" in hata_str or "NOT_FOUND" in hata_str:
                        break
                    if "429" in hata_str or "RESOURCE_EXHAUSTED" in hata_str:
                        if "limit: 0" in hata_str:
                            break
                        time.sleep(4)
                        continue
                    time.sleep(1)
    raise Exception(f"İşlem tamamlanamadı. (Denenen modeller: {modeller} | Detay: {son_hata})")

def ders_sayfalarini_oku_ve_coz(api_key, ders_adi, dosyalar, beklenen_adet):
    resimler = [resim_hazirla(dosya) for dosya in dosyalar]
    yuksek_dogruluk = (ders_adi == "Matematik")
    
    json_ornek = '''
    {
      "sorular": [
        {
          "soru_no": 1,
          "soru_tipi": "coktan_secmeli veya klasik",
          "okunabilir_mi": true,
          "soru_metni": "Varsa okuma metni + soru kökü",
          "sik_a": "A şıkkı",
          "sik_b": "B şıkkı",
          "sik_c": "C şıkkı",
          "sik_d": "D şıkkı",
          "aciklama": "Adım adım 4 işlemle çözüm. En sona 'Bulunan Sayı: [DEĞER]\\nSonuç: Doğru cevap [ŞIK] şıkkı!' yaz",
          "dogru_cevap": "A, B, C veya D (klasikse yazılı cevap)"
        }
      ],
      "okunamayan_notu": ""
    }
    '''

    if ders_adi == "Matematik":
        anlatim_kurali = (
            "3. MATEMATİK ÇÖZÜM VE KESİN DOĞRULAMA (ÇOK ÖNEMLİ): "
            "Önce sorudaki sayıları ve isteneni dikkatlice oku. Asla tahmin yürütme, tüm 4 işlemleri tek tek hesapla. "
            "'aciklama' kısmını 10-11 yaşındaki bir 5. sınıf öğrencisinin anlayacağı sıcak, basit bir dille (x, y denklemi kullanmadan, sadece 4 işlemle) adım adım yaz:\n"
            "1. Adım: ...\n"
            "2. Adım: ...\n"
            "Bulunan Sayı: [Hesapladığın tam sayı veya kesir sonucu]\n"
            "Sonuç: Doğru cevap [A/B/C/D] şıkkı!\n"
            "Son olarak bulduğun sayının A, B, C, D şıklarından hangisinde yazdığına bak ve 'dogru_cevap' alanına O ŞIKKIN HARFİNİ yaz!"
        )
    else:
        anlatim_kurali = (
            "3. ÇÖZÜM VE ŞIK DOĞRULAMA: Önce 'aciklama' alanında soruyu 10-11 yaşındaki bir 5. sınıf öğrencisinin anlayacağı sıcak ve basit 2-3 cümleyle çöz "
            "(İngilizce sorularının açıklamasını Türkçe yap) ve sonuna 'Sonuç: Doğru cevap [ŞIK] şıkkı!' yaz. Ardından 'dogru_cevap' alanına BİREBİR AYNI şıkkı yaz."
        )
    
    prompt = (
        f"Sen dikkatli ve uzman bir 5. sınıf öğretmenisin. {ders_adi} dersine ait {len(resimler)} sayfadan toplam {beklenen_adet} soruyu eksiksiz çıkar ve çöz.\n"
        "KURALLAR:\n"
        "1. Çoktan seçmeli sorularda A, B, C, D şıklarının 4'ünü de fotoğraftan birebir oku (en sağdaki D şıkkını atlama). Şıksız/boşluk doldurma sorulara 'klasik' yaz ve şıkları boş bırak.\n"
        "2. Paragraf/okuma metni varsa ilgili her sorunun 'soru_metni' başına ekle.\n"
        f"{anlatim_kurali}\n"
        "Yanıtı SADECE JSON ver:\n" + json_ornek
    )
    
    return yapay_zeka_ile_analiz_et(api_key, [prompt] + resimler, yuksek_dogruluk=yuksek_dogruluk)

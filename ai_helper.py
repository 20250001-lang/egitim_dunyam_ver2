import io
import json
import time
import re
from PIL import Image
from google import genai
from google.genai import types

def resim_hazirla(dosya):
    img = Image.open(dosya)
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    max_boyut = 1150
    if max(img.size) > max_boyut:
        img.thumbnail((max_boyut, max_boyut), Image.Resampling.LANCZOS)
    tampon = io.BytesIO()
    img.save(tampon, format="JPEG", quality=78, optimize=True)
    tampon.seek(0)
    return Image.open(tampon)

def aktif_modelleri_getir(client):
    tercih_sirasi = [
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.6-flash",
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
    return json.loads(temiz)

def yapay_zeka_ile_analiz_et(api_key, icerik):
    # Hem v1 hem varsayılan istemciyi sırayla deneyerek 404 sürüm uyumsuzluğunu aş
    istemciler = [
        genai.Client(api_key=api_key, http_options={"api_version": "v1"}),
        genai.Client(api_key=api_key),
    ]
    modeller = aktif_modelleri_getir(istemciler[1])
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
                            "temperature": 0.1,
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
          "dogru_cevap": "A/B/C/D veya yazılı cevap",
          "aciklama": "5. sınıf (10-11 yaş) öğrencisinin anlayacağı basit ve adım adım çözüm"
        }
      ],
      "okunamayan_notu": ""
    }
    '''

    if ders_adi == "Matematik":
        anlatim_kurali = (
            "3. MATEMATİK ÇÖZÜM ANLATIMI (ÇOK ÖNEMLİ): Cevabı mutlaka kendin 4 işlem yaparak doğrula. "
            "'aciklama' kısmını 10-11 yaşındaki bir 5. sınıf öğrencisinin tek başına okuyup kolayca anlayacağı sıcak, sade bir dille yaz. "
            "Kesinlikle 'x', 'y' gibi lise/ortaokul denklemleri veya karmaşık formüller kullanma! "
            "Bunun yerine sadece 4 işlem (toplama, çıkarma, çarpma, bölme) yaparak şu formatta adım adım anlat:\n"
            "1. Adım: (Verilenleri basitçe açıkla ve ilk işlemi göster, örn: 24 + 16 = 40)\n"
            "2. Adım: (Sonraki işlemi göster, örn: 40 ÷ 4 = 10)\n"
            "Sonuç: (Kısa ve motive edici bir cümleyle doğru cevabı söyle)."
        )
    else:
        anlatim_kurali = (
            "3. ÇÖZÜM ANLATIMI: Doğru cevabı dikkatlice doğrula. 'aciklama' kısmını 10-11 yaşındaki bir 5. sınıf öğrencisinin "
            "kolayca anlayacağı sıcak, basit ve öğretici 2-3 kısa cümleyle yaz (İngilizce sorularının açıklamasını Türkçe yap)."
        )
    
    prompt = (
        f"Sen sevecen ve uzman bir 5. sınıf ilkokul öğretmenisin. {ders_adi} dersine ait {len(resimler)} sayfadan toplam {beklenen_adet} soruyu eksiksiz çıkar.\n"
        "KURALLAR:\n"
        "1. Çoktan seçmeli sorularda A, B, C, D şıklarının 4'ünü de eksiksiz oku (en sağdaki D şıkkını atlama). Şıksız/boşluk doldurma sorulara 'klasik' yaz ve şıkları boş bırak.\n"
        "2. Paragraf/okuma metni varsa ilgili her sorunun 'soru_metni' başına ekle.\n"
        f"{anlatim_kurali}\n"
        "Yanıtı SADECE JSON ver:\n" + json_ornek
    )
    
    return yapay_zeka_ile_analiz_et(api_key, [prompt] + resimler)


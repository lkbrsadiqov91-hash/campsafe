# CampSafe — Çoxotaqlı Binalar üçün 5 Saniyəlik Canlı Monitorinq Sistemi & Mobil PWA

**CampSafe**, universitetlər, tələbə şəhərcikləri, yataqxanalar, otellər və ofis binaları üçün nəzərdə tutulmuş qabaqcıl yanğın və qaz sızması monitorinq proqram təminatıdır.

Sistem hər bir otaqdan hər **5 saniyədən bir** canlı telemetriya (temperatur °C və qaz/tüstü PPM) toplayır və məsul şəxsə dərhal **hansı mərtəbədə və hansı otaqda** təhlükə yarandığını göstərərək preventiv tədbirlər görməyə imkan verir.

---

## 🌟 Əsas Xüsusiyyətlər

1. **5 Saniyəlik Canlı Otaq və Mərtəbə Telemetriyası**:
   - Sensorlar HTTP REST API və ya TCP JSON rozetkası (port `5050`) üzərindən hər 5 saniyədən bir cari temperatur və qaz göstəricilərini ötürür.
   - Veb paneldə hər 5 saniyəlik puls üçün canlı geri sayım indikatoru və dinamik qrafiklər göstərilir.
2. **Quraşdırılmış Canlı Simulyasiya Otağı ("Simulyasiya Otağı — 101", 1-ci Mərtəbə)**:
   - Sistem işə düşdüyü andan etibarən arxa fonda canlı simulyator hər 5 saniyədən bir real telemetriya göndərir.
   - Veb paneldən tək toxunuşla **Qaz Sızması**, **Yanğın / Yüksək Temperatur** və ya **Qarışıq Təhlükə** sınağı yaradaraq sistemin reaksiyasını dərhal yoxlamaq mümkündür.
3. **Avtomatik Vəziyyət (Status) İdarəetməsi**:
   - `NORMAL`: Bütün parametrlər təhlükəsiz hədlər daxilindədir.
   - `KRİTİK`: Qaz sızması (&ge; 300 PPM) və ya yüksək temperatur (&ge; 50°C) aşkar edildikdə dərhal qırmızı həyəcan baneri və protokol işə düşür.
   - `TƏSDİQLƏNİB`: Növbətçi məsul şəxs həyəcan siqnalını qəbul etdikdə sensor göstəriciləri silinmədən vəziyyət sarı rejimə keçir.
   - `OFFLINE`: Sensor 15 saniyə (3 dövr) ərzində məlumat göndərmədikdə cihaz avtomatik oflayn qeyd olunur.
4. **Mobil PWA Dəstəyi ("Ana Ekrana Əlavə Et")**:
   - `manifest.json` və `sw.js` (Service Worker) ilə təchiz olunub.
   - Android və iOS cihazlarda brauzerdən dərhal ana ekrana quraşdırılaraq nativ mobil tətbiq kimi istifadə edilə bilər.
5. **Hadisə Qeydləri və CSV Hesabat İxracı**:
   - Baş vermiş bütün insidentlər bazada arxivlənir və bir kliklə Excel uyğun CSV formatında yüklənir.

---

## 📁 Layihə Arxitekturası

```text
campsafe-monitoring/
├── config.py             # Şəbəkə portları, 5s intervallar və təhlükə hədləri
├── database.py           # SQLite verilənlər bazası layihəsi və CRUD əməliyyatları
├── simulator.py          # 101 nömrəli otaq üçün 5 saniyəlik canlı simulyator
├── main.py               # FastAPI veb server, REST API və TCP qəbulu
├── requirements.txt      # Minimal təmiz asılılıqlar (fastapi, uvicorn, pydantic)
├── static/               # Müasir PWA veb interfeysi
│   ├── index.html        # Əsas monitorinq paneli və kritik həyəcan baneri
│   ├── styles.css        # Responsive tünd təhlükəsizlik mövzusu
│   ├── app.js            # 5 saniyəlik canlı sinxronizasiya və simulyasiya idarəsi
│   ├── manifest.json     # PWA konfiqurasiyası
│   ├── sw.js             # Oflayn keş və xidmət işçisi
│   └── icons/            # 192x192 və 512x512 PWA nişanları
├── tests/
│   └── test_campsafe.py  # 5 saniyəlik simulyasiya və təhlükə testləri
└── README.md             # Layihə sənədləşməsi (Azərbaycan dilində)
```

---

## 🚀 Quraşdırma və Yerli Başlatma (Local Run)

### 1. Asılılıqların Quraşdırılması
Python 3.10+ mühitində:

```bash
pip install -r requirements.txt
```

### 2. Monitorinq Serverinin Başladılması
Layihə qovluğunda aşağıdakı əmri icra edin:

```bash
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

Brauzerdə açın: **[http://localhost:8000](http://localhost:8000)**

---

## 📱 Mobil Telefonda PWA kimi Quraşdırma

CampSafe mütərəqqi veb tətbiqidir (Progressive Web App):
- **Android (Chrome)**: Sayta daxil olduqda yuxarıda görünən **"Ana Ekrana Əlavə Et"** düyməsinə klikləyin və ya brauzer menyusundan *"Add to Home screen"* seçin.
- **iOS (Safari)**: Paylaş (*Share*) düyməsinə toxunub *"Ana Ekrana Əlavə Et"* (*Add to Home Screen*) bəndini seçin.

Tətbiq telefonunuzun menyusuna CampSafe adı və loqosu ilə ayrıca tam ekran proqram kimi əlavə olunacaq.

---

## 🧪 Canlı Test Simulyatorunun İşləmə Qaydası

Monitorinq panelini açdıqda:
1. **"Simulyasiya Otağı — 101"** hər 5 saniyədən bir avtomatik normal göstəricilər göndərir (~22.5°C, ~45 PPM).
2. **"Qaz Sızması Sınağı"** düyməsinə kliklədikdə qaz səviyyəsi dərhal 500+ PPM-ə qalxır:
   - Yuxarıda **qırmızı kritik həyəcan baneri** açılır.
   - Mərtəbə (1-ci Mərtəbə) və qəza təlimatı göstərilir.
3. **"Siqnalı Təsdiq Et"** düyməsini sıxdıqda status `TƏSDİQLƏNİB` rejiminə keçir.
4. **"Normal Vəziyyətə Qaytar"** ilə otaq ilkin sabit rejiminə qaytarılır.

---

## 🔬 Testlərin İcrası

Vahid və inteqrasiya testlərini yoxlamaq üçün:

```bash
python -m unittest discover -s tests -v
```

---

## 🔒 Təhlükəsizlik və Standartlar
- **FHN 112 Təlimatlarına uyğun bildirişlər**
- **CSV İxracında Azərbaycan şriftlərinin dəstəyi (UTF-8 BOM)**
- **Sensor kəsilmələrinə qarşı OFFLINE avtomatik detektoru**

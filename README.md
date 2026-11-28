# CampSafe — Real Vaxt Otaq Temperaturu və Qaz/Tüstü Monitorinq Sistemi

**CampSafe**, düşərgə, yataqxana, laboratoriya və ya digər qapalı məkanlardakı otaqların **temperatur**, **qaz** və **tüstü** göstəricilərini Wi-Fi üzərindən real vaxt rejimində izləyən masaüstü və mobil monitorinq sistemidir.

## Əsas Xüsusiyyətlər

- **Real Vaxt Wi-Fi TCP Dinləyicisi (`5050` portu):** ESP8266/ESP32 cihazlarından və ya simulyatordan sətir-sətir JSON (`\n` ilə ayrılmış) paketlərini qəbul edir və etibarsız məlumatları təhlükəsiz şəkildə rədd edir.
- **Avtomatik Cihaz Qeydiyyatı:** Yeni `device_id` ilə məlumat göndərən sensorlar avtomatik olaraq otaqlar siyahısına əlavə olunur və hadisə jurnalında qeydə alınır.
- **4 Status Səviyyəsi:**
  - `NORMAL` — Bütün göstəricilər təyin edilmiş hədlər daxilindədir.
  - `KRİTİK` — Temperatur, qaz və ya tüstü göstəricisi həddi aşıb.
  - `TƏSDİQLƏNİB` — Kritik həyəcan operator tərəfindən təsdiqlənib (real sensor göstəriciləri saxlanılır).
  - `OFFLINE` — Sensor `10` saniyə ərzində məlumat göndərməyib.
- **Azərbaycan Dilində Masaüstü Panel (`tkinter`):** Üst xəbərdarlıq banneri, KPI göstəriciləri, otaq əlavə etmə/redaktə/silmə (CRUD), həyəcan təsdiqləmə və canlı hadisə jurnalı.
- **Mobil Veb Panel (`8080` portu):** Lokal şəbəkədə telefon və ya brauzerdən `http://<lokal-ip>:8080` ünvanı ilə real vaxt vəziyyətini izləmək və `/api/ack` vasitəsilə həyəcanı təsdiqləmək imkanı.
- **CSV İxracı:** Bütün hadisə jurnallarını Azərbaycan dilində sütun başlıqları ilə `UTF-8` CSV faylı kimi ixrac etmək mümkündür.
- **SQLite Verilənlər Bazası:** İlk işəsalmada bazada otaq olmadıqda avtomatik nümunə otaqlar (`Otaq 101`, `Otaq 204`, `Laboratoriya 302`) yaradılır.

## Layihə Strukturu

```text
campsafe-monitoring/
├── .gitignore
├── netlify.toml
├── package.json
├── README.md
├── requirements.txt
├── netlify/
│   └── functions/
│       └── api.mjs
├── web/
│   ├── index.html
│   ├── manifest.json
│   ├── sw.js
│   └── icons/
│       ├── icon.svg
│       ├── icon-192.png
│       └── icon-512.png
└── src/
    ├── __init__.py
    ├── config.py
    ├── database.py
    ├── app.py
    └── simulators/
        ├── __init__.py
        └── esp_simulator.py
```

## Quraşdırma və İşə Salma

Layihə Python 3.10+ standart kitabxanası (`tkinter`, `sqlite3`, `socket`, `http.server`) üzərində qurulub, əlavə paket quraşdırmaq tələb olunmur.

### 1. Əsas Monitorinq Tətbiqini Başladın

```bash
python -m src.app
```

Tətbiq açıldıqda:
- Wi-Fi TCP dinləyicisi `0.0.0.0:5050` ünvanında işə düşür.
- Mobil veb panel `http://127.0.0.1:8080` (və ya lokal IP ünvanı ilə `http://<lokal-ip>:8080`) üzərindən əlçatan olur.

## Simulyatorun İstifadəsi

Real ESP cihazı olmadan sistemi sınaqdan keçirmək üçün ikinci terminalda simulyatoru işə salın:

```bash
python -m src.simulators.esp_simulator
```

Simulyator standart olaraq `ESP-101` (`Otaq 101`, `1-ci mərtəbə`) üçün hər 2 saniyədən bir məlumat göndərir və **hər 5-ci addımda kritik hədd aşımı** yaradır.

### Əlavə Parametrlərlə İstifadə

```bash
python -m src.simulators.esp_simulator --host 127.0.0.1 --port 5050 --device-id ESP-204 --room "Otaq 204" --floor "2-ci mərtəbə" --interval 1.5 --steps 15
```

### Parametrlərin İzahı

- `--host`: Serverin IP ünvanı (standart: `127.0.0.1`)
- `--port`: TCP portu (standart: `5050`)
- `--device-id`: Sensor cihazının identifikatoru (standart: `ESP-101`)
- `--room`: Otaq adı (standart: `Otaq 101`)
- `--floor`: Mərtəbə adı (standart: `1-ci mərtəbə`)
- `--interval`: Göndəriş intervalı saniyə ilə (standart: `2.0`)
- `--steps`: Göndəriləcək paket sayı, `0` limitsiz deməkdir (standart: `0`)
- `--dry-run`: TCP/HTTP bağlantısı açmadan paketləri konsola çap edir
- `--http-url`: Netlify və ya veb serverə HTTP POST ilə göndərmək üçün ünvan (məsələn: `https://sizin-sayt.netlify.app/api/telemetry`)
- `--api-key`: Veb serverdə `TELEMETRY_API_KEY` təyin olunubsa göndəriləcək API açarı

## Netlify Sayt Deployu və Mobil Tətbiq (PWA)

Layihə **Netlify** üzərində sayt kimi deploy olunmağa tam hazırdır (`netlify.toml`, `web/` və `netlify/functions/api.mjs`):

1. Kodu GitHub repozitoriyanıza göndərin və Netlify-də **Add new site -> Import an existing project** seçin.
2. Netlify `netlify.toml` faylından avtomatik olaraq `publish = "web"` və `functions = "netlify/functions"` ayarlarını oxuyacaq.
3. **Site configuration -> Environment variables** bölməsində aşağıdakı dəyişənləri təyin edin:
   - `ADMIN_USERNAME` — Admin istifadəçi adı (təyin edilməzsə standart: `admin`)
   - `ADMIN_PASSWORD` — Admin şifrəsi (mütləq güclü şifrə təyin edin; standart: `CampSafe2026!`)
   - `SESSION_SECRET` — Sessiya imzalama açarı (ixtiyari uzun gizli mətn)
   - `TELEMETRY_API_KEY` — *(İstəyə bağlı)* Sensorların `/api/telemetry` ünvanına məlumat göndərməsi üçün açar
4. Deploy tamamlandıqdan sonra sayt **PWA (Progressive Web App)** kimi işləyir:
   - **Android (Chrome/Edge):** Saytdakı **"Mobil Tətbiqi Quraşdır"** düyməsinə toxunaraq tətbiqi birbaşa telefona yükləmək olar.
   - **iPhone / iPad (Safari):** **Paylaş -> Əsas Ekrana Əlavə Et** seçimi ilə mobil tətbiq kimi quraşdırılır.
5. Simulyatoru birbaşa Netlify saytına qoşmaq üçün:

```bash
python -m src.simulators.esp_simulator --http-url https://SIZIN-SAYT.netlify.app/api/telemetry
```

### GitHub-sız Fayl Ataraq Deploy (Netlify Drop)

Əgər GitHub olmadan birbaşa fayl ataraq saytı açmaq istəyirsinizsə, [https://app.netlify.com/drop](https://app.netlify.com/drop) səhifəsinə **yalnız `web` qovluğunu** sürüşdürüb atın (`C:\Users\elekb\.gemini\antigravity\scratch\campsafe-monitoring\web`).
- **Qeyd:** Netlify Drop yalnız statik faylları dərc edir (serverless funksiyalar işləmir). Bu halda [web/index.html](web/index.html) avtomatik olaraq **Statik Demo Rejiminə** keçir — PWA quraşdırma, admin girişi (`admin` / `CampSafe2026!`), sınaq həyəcanları, otaq idarəetməsi və CSV ixracı brauzer daxilində işləyir. Real server API-si (`/api/telemetry`) üçün Netlify CLI (`netlify deploy --prod`) və ya GitHub deployu lazımdır.

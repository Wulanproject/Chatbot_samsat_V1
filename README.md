# Chatbot Layanan Administrasi Kendaraan Bermotor — Samsat Sumber Kabupaten Cirebon

**Judul Penelitian / PKL:**  
*"Penerapan Stemming Sastrawi dan Support Vector Machine (SVM) untuk Klasifikasi Intent pada Aplikasi Mobile Chatbot Layanan Administrasi Kendaraan Bermotor di Samsat Sumber Kabupaten Cirebon"*

---

## Arsitektur Proyek

```text
PROJEK PKL CHATBOT/
├── backend/                          # Backend NLP & REST API (Python + FastAPI)
│   ├── app/
│   │   ├── data/
│   │   │   ├── dataset_intents.json  # Dataset 11 intent (250 sampel) + respons resmi Samsat Sumber
│   │   │   └── slang_dict.json       # Kamus normalisasi singkatan & kata tidak baku
│   │   ├── nlp/
│   │   │   ├── preprocessor.py       # Case Folding, Cleaning, Normalisasi, Tokenizing, Stopword, Stemming Sastrawi
│   │   │   └── classifier.py         # TF-IDF Vectorizer (1–2 gram) + SVM + Guard Out-of-Scope
│   │   ├── main.py                   # Endpoint FastAPI (/health, /api/chat, /api/preprocess, /api/intents, /api/metrics)
│   │   └── schemas.py                # Skema Pydantic request/response
│   ├── models/                       # Output model terlatih & grafik evaluasi
│   │   ├── svm_intent_model.joblib
│   │   ├── evaluation_report.json
│   │   ├── confusion_matrix.png
│   │   └── stemming_comparison.png
│   ├── scripts/
│   │   ├── train_and_evaluate.py     # Pelatihan, perbandingan tanpa/dengan Sastrawi, & evaluasi metrik
│   │   └── test_cli.py               # Pengujian interaktif via terminal
│   ├── tests/
│   │   └── test_api.py               # Pengujian otomatis endpoint FastAPI & klasifikasi SVM
│   ├── requirements.txt
│   └── run.py                        # Menjalankan server uvicorn (0.0.0.0:8000)
│
└── mobile/                           # Aplikasi Mobile React Native (Expo + TypeScript)
    ├── src/
    │   ├── components/
    │   │   ├── ChatBubble.tsx        # Tampilan bubble chat + panel Inspeksi NLP (Sastrawi & SVM)
    │   │   ├── Header.tsx            # Header Samsat Sumber + status koneksi + tombol NLP/Reset/Settings
    │   │   ├── QuickActions.tsx      # Tombol cepat 5 layanan utama & info Samsat Sumber
    │   │   └── ServerConfigModal.tsx # Pengaturan alamat IP server API
    │   ├── services/api.ts           # Client REST API ke backend FastAPI
    │   ├── theme/colors.ts           # Palet warna antarmuka
    │   └── types/chat.ts             # Definisi tipe TypeScript
    ├── App.tsx                       # Layar utama chatbot
    ├── app.json
    ├── package.json
    └── tsconfig.json
```

---

## Layanan Administrasi yang Didukung

1. **Pajak Tahunan** (KTP asli pemilik sesuai STNK, STNK asli)
2. **Perpanjangan STNK 5 Tahunan (Ganti Pelat)** (KTP asli + FC 2 lembar, STNK asli + FC 1 rangkap, BPKB asli + FC 1 rangkap, kendaraan wajib cek fisik, surat kuasa bermeterai jika diwakilkan, Map)
3. **Balik Nama Kendaraan (BBN)** (KTP asli pemilik baru + FC 4 lembar, STNK asli + FC 2 rangkap, BPKB asli + FC 2 rangkap, kuitansi jual beli bermeterai Rp10.000 ditandatangani pembeli, kendaraan wajib cek fisik)
4. **STNK Hilang (Duplikat STNK)** (KTP asli pemilik, BPKB asli / surat keterangan leasing atau bank, laporan kehilangan dari kepolisian, bukti cek fisik kendaraan [kendaraan wajib hadir], keterangan media koran/radio [penerbitan iklan kehilangan], keterangan unit Lakalantas, keterangan Min Tilang, keterangan BAP Reskrim; butir 6–8 diurus di Bagian Administrasi Lantas Polresta Cirebon)
5. **Mutasi Keluar** (KTP asli pemilik baru, SKKP asli, STNK asli, BPKB asli, kuitansi jual beli bermeterai, bukti cek fisik kendaraan, Map)
6. **Intent Pendukung:** Sapaan (`salam`), Ucapan Terima Kasih (`terima_kasih`), Daftar Layanan (`menu_layanan`), Informasi Cek Fisik (`info_cek_fisik`), Pengurusan Diwakilkan (`info_diwakilkan`), serta Informasi Lokasi Samsat Sumber (`lokasi_samsat`).

---

## Ringkasan Evaluasi Model (Dataset 250 Sampel, Split 80/20)

| Skenario | Test Accuracy | Macro F1-Score | 5-Fold CV Accuracy |
|---|---:|---:|---:|
| Tanpa Stemming + SVM Linear | 96.00% | 95.57% | 94.80% (±3.25%) |
| **Stemming Sastrawi + SVM Linear** *(Digunakan)* | **96.00%** | **95.57%** | **95.60% (±2.33%)** |
| Stemming Sastrawi + SVM RBF | 96.00% | 95.89% | 95.60% (±2.33%) |

Grafik `confusion_matrix.png` dan `stemming_comparison.png` tersedia di folder `backend/models/` untuk kebutuhan dokumentasi laporan PKL.

---

## Cara Menjalankan Proyek

### 1. Menjalankan Backend API (FastAPI)

```powershell
cd backend
.\.venv\Scripts\python.exe run.py
```

- Dokumentasi interaktif Swagger API dapat dibuka di: `http://localhost:8000/docs`
- Untuk melatih ulang model & membuat ulang grafik evaluasi:
  ```powershell
  .\.venv\Scripts\python.exe scripts\train_and_evaluate.py
  ```
- Untuk pengujian terminal interaktif:
  ```powershell
  .\.venv\Scripts\python.exe scripts\test_cli.py
  ```
- Untuk menjalankan unit test API:
  ```powershell
  .\.venv\Scripts\python.exe -m unittest tests\test_api.py -v
  ```

### 2. Menjalankan Aplikasi Mobile (React Native Expo)

```powershell
cd mobile
npm.cmd install
npx.cmd expo start
```

- **Di HP fisik (Expo Go):** Pastikan HP dan laptop berada di jaringan Wi-Fi yang sama, scan QR code dari terminal, lalu ubah alamat backend lewat ikon **Pengaturan (⚙)** di pojok kanan atas aplikasi ke `http://<IP-LAPTOP>:8000`.
- **Di Android Emulator:** Gunakan alamat default `http://10.0.2.2:8000`.
- **Di Browser Web:** Tekan `w` saat `expo start` berjalan dan gunakan `http://localhost:8000`.
- **Mode Inspeksi NLP:** Aktifkan tombol **NLP** pada header aplikasi untuk melihat hasil normalisasi, stopword removal, *stemming* Sastrawi, dan *confidence score* SVM pada setiap balasan chatbot.

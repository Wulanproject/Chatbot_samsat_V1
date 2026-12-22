# Chatbot Layanan Administrasi Kendaraan Bermotor — Samsat Sumber Kabupaten Cirebon

**Judul Penelitian / PKL:**  
*"Penerapan Stemming Sastrawi dan Support Vector Machine (SVM) untuk Klasifikasi Intent pada Aplikasi Mobile Chatbot Layanan Administrasi Kendaraan Bermotor di Samsat Sumber Kabupaten Cirebon"*

---

## Arsitektur Proyek

```text
Chatbot Samsat/
├── backend/                          # Backend NLP, STT & REST API (Python + FastAPI)
│   ├── app/
│   │   ├── data/
│   │   │   ├── dataset_intents.json  # Dataset v1.3.0 (17 intent, 424 sampel mentah / 412 unik)
│   │   │   └── slang_dict.json       # Kamus normalisasi singkatan & kata tidak baku
│   │   ├── nlp/
│   │   │   ├── preprocessor.py       # Case Folding, Cleaning (u/, e-ktp), Normalisasi, Tokenizing, Stopword, Stemming Sastrawi
│   │   │   ├── classifier.py         # TF-IDF (Word / Hybrid Word+Char) + SVM + Guard OOV & Staleness Check
│   │   │   └── speech.py             # Konversi audio ffmpeg ke WAV 16kHz mono + Google Web Speech (id-ID)
│   │   ├── main.py                   # Endpoint FastAPI (/health, /api/chat, /api/voice-chat, /api/preprocess, /api/intents, /api/metrics)
│   │   └── schemas.py                # Skema Pydantic request/response + validasi input
│   ├── models/                       # Output model terlatih & grafik evaluasi
│   │   ├── svm_intent_model.joblib
│   │   ├── evaluation_report.json
│   │   ├── confusion_matrix.png
│   │   └── stemming_comparison.png
│   ├── scripts/
│   │   ├── train_and_evaluate.py     # Deduplikasi, pelatihan, perbandingan 4 skenario, kalibrasi OOS, & grafik evaluasi
│   │   └── test_cli.py               # Pengujian interaktif via terminal
│   ├── tests/
│   │   └── test_api.py               # Unit test endpoint FastAPI, slang traps, voice chat, validasi input & OOS
│   ├── requirements.txt
│   └── run.py                        # Menjalankan server uvicorn (HOST, PORT, RELOAD via env var)
│
└── mobile/                           # Aplikasi Mobile & Web React Native (Expo + TypeScript)
    ├── src/
    │   ├── components/
    │   │   ├── ChatBubble.tsx        # Bubble chat (bold/italic/code, tautan WA, tombol layanan, panel Inspeksi NLP + Top-3)
    │   │   ├── Header.tsx            # Header + status koneksi (tap untuk coba lagi) + toggle TTS/NLP/Reset/Settings
    │   │   ├── QuickActions.tsx      # 13 tombol cepat layanan utama & FAQ wajib pajak
    │   │   └── ServerConfigModal.tsx # Pengaturan URL backend (validasi, preset, & tes koneksi inline)
    │   ├── hooks/
    │   │   ├── useTextToSpeech.ts    # Text-to-Speech Bahasa Indonesia (expo-speech / Web SpeechSynthesis)
    │   │   └── useVoiceInput.ts      # Input suara (Web Speech API / expo-audio maks. 30 detik + batal)
    │   ├── services/api.ts           # Client REST API + ApiHttpError + normalisasi URL
    │   ├── theme/colors.ts           # Palet warna antarmuka
    │   ├── types/chat.ts             # Definisi tipe TypeScript
    │   └── utils/storage.ts          # Persistensi pengaturan (AsyncStorage)
    ├── App.tsx                       # Layar utama chatbot
    ├── app.json
    ├── package.json
    └── tsconfig.json
```

---

## Layanan & Intent yang Didukung (17 Intent)

### 5 Layanan Administrasi Utama
1. **`pajak_tahunan`** — Pajak Tahunan (KTP asli pemilik sesuai STNK, STNK asli)
2. **`perpanjangan_5_tahunan`** — Perpanjangan STNK 5 Tahunan / Ganti Pelat (KTP asli + FC 2 lembar, STNK asli + FC 1 rangkap, BPKB asli / Surat Keterangan Leasing atau Bank + FC 1 rangkap, kendaraan wajib cek fisik, surat kuasa bermeterai jika diwakilkan, Map)
3. **`balik_nama`** — Balik Nama Kendaraan / BBN (KTP asli pemilik baru + FC 4 lembar, STNK asli + FC 2 rangkap, BPKB asli + FC 2 rangkap, kuitansi jual beli bermeterai Rp10.000 ditandatangani pembeli, kendaraan wajib cek fisik)
4. **`stnk_hilang`** — STNK Hilang / Duplikat STNK (KTP asli pemilik, BPKB asli / surat keterangan leasing atau bank, laporan kehilangan kepolisian, bukti cek fisik kendaraan, keterangan media koran/radio, Lakalantas, Min Tilang, BAP Reskrim)
5. **`mutasi_keluar`** — Mutasi Keluar (KTP asli pemilik baru, SKKP asli, STNK asli, BPKB asli, kuitansi jual beli bermeterai, bukti cek fisik kendaraan, Map)

### 12 Intent Pendukung & FAQ Wajib Pajak
6. **`salam`** — Sapaan & Pembuka
7. **`terima_kasih`** — Ucapan Terima Kasih & Penutup
8. **`menu_layanan`** — Daftar Layanan & Bantuan
9. **`syarat_pajak_umum`** — Syarat Pajak Motor/Mobil & Perbedaan Layanan
10. **`jam_operasional`** — Jam Operasional & Hari Buka Samsat Sumber
11. **`lokasi_samsat`** — Lokasi, Layanan & Kontak WhatsApp Resmi (`0811-2230-1818`)
12. **`waktu_dan_antrean`** — Estimasi Lama Proses & Informasi Antrean
13. **`cek_pajak_dan_biaya`** — Cek Biaya Pajak, Denda & Jatuh Tempo
14. **`bayar_pajak_online`** — Pembayaran Pajak Online & Tanpa Bawa Kendaraan
15. **`info_cek_fisik`** — Informasi Cek Fisik Kendaraan
16. **`kendala_ktp_dan_perwakilan`** — Aturan KTP, Pajak Orang Lain & Surat Kuasa
17. **`kendala_bpkb_dan_dokumen`** — Ketentuan BPKB, Leasing & Keaslian Dokumen

---

## Ringkasan Evaluasi Model (Dataset v1.3.0: 424 Sampel Mentah / 412 Sampel Unik, Split 80/20)

Dataset dideduplikasi berdasarkan `(intent, text_stemmed)` sebelum split 80/20 stratified (329 train, 83 test) untuk mencegah *data leakage*.

| Skenario | Test Accuracy | Macro F1-Score | 5-Fold CV Accuracy |
|---|---:|---:|---:|
| Tanpa Stemming + SVM Linear | 90.36% | 89.61% | 86.65% (±3.52%) |
| Stemming Sastrawi + SVM Linear | 91.57% | 91.12% | 87.87% (±3.76%) |
| **Stemming Sastrawi + Hybrid Word+Char + SVM Linear** *(Dipilih)* | **92.77%** | **91.99%** | **88.11% (±2.35%)** |
| Stemming Sastrawi + SVM RBF | 84.34% | 83.36% | 86.89% (±2.37%) |

- **Penolakan Out-of-Scope (OOS):** **14/15 (93.33%)** menggunakan kombinasi **OOV Vocabulary Coverage Guard** (`min_vocab_coverage = 0.45` untuk input ≥ 3 token) dan **`confidence_threshold = 0.35`**.
- **Deteksi Model Usang:** Model menyimpan SHA-256 `data_hash` dari `dataset_intents.json` + `slang_dict.json`; endpoint `/health` melaporkan `model_stale: true` jika dataset berubah sebelum retrain.
- Grafik `confusion_matrix.png` dan `stemming_comparison.png` tersedia di folder `backend/models/`.

---

## Cara Menjalankan Proyek

### 1. Setup & Menjalankan Backend API (FastAPI)

Buat virtual environment terlebih dahulu (karena `.venv/` tidak disimpan di git):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Atau menggunakan `uv` (jika terpasang):

```powershell
uv venv backend\.venv --python 3.12
uv pip install --python backend\.venv\Scripts\python.exe -r backend\requirements.txt
```

Menjalankan server API:

```powershell
cd backend
.\.venv\Scripts\python.exe run.py
```

- Dokumentasi interaktif Swagger UI: `http://localhost:8000/docs`
- Environment variable opsional:
  - `HOST` (default `0.0.0.0`)
  - `PORT` (default `8000`)
  - `RELOAD` (default `true`; set `false` untuk produksi)
  - `CORS_ORIGINS` (default `*` dengan `allow_credentials=False`; isi daftar origin dipisah koma untuk mengaktifkan kredensial lintas domain)
- Melatih ulang model & membuat ulang grafik evaluasi:
  ```powershell
  .\.venv\Scripts\python.exe scripts\train_and_evaluate.py
  ```
- Pengujian terminal interaktif:
  ```powershell
  .\.venv\Scripts\python.exe scripts\test_cli.py
  ```
- Menjalankan unit test otomatis:
  ```powershell
  .\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
  ```
- **Catatan Log Fallback:** Pertanyaan yang masuk `fallback` dicatat secara lokal ke `backend/logs/fallback_queries.jsonl` (tidak di-commit) untuk bahan peningkatan dataset.

### 2. Fitur Voice Chat (Speech-to-Text & Text-to-Speech)

- **Endpoint backend:** `POST /api/voice-chat` menerima upload audio (`multipart/form-data`, field `audio`, dibaca *chunked* dengan batas **10 MB**), mengonversi ke WAV 16 kHz mono via `imageio-ffmpeg` di threadpool agar tidak memblokir event loop, lalu mentranskripsi dengan Google Web Speech (`id-ID`). *Memerlukan koneksi internet.*
- **Aplikasi Mobile (Expo Go):** Merekam audio hingga **30 detik** menggunakan `expo-audio` (dilengkapi timer dan tombol **Batal**) lalu mengirim ke `/api/voice-chat`.
- **Browser Web:** Menggunakan Web Speech API (`id-ID`) untuk STT dan `speechSynthesis` (`voiceschanged`) untuk TTS. Pada HTTP LAN non-localhost, browser memblokir mikrofon sehingga disarankan menggunakan HTTPS, localhost, atau Expo Go.

### 3. Menjalankan Aplikasi Mobile / Web (React Native Expo)

```powershell
cd mobile
npm.cmd install
npm.cmd run typecheck
npx.cmd expo start
```

- **Di HP fisik (Expo Go):** Pastikan HP dan laptop berada di jaringan Wi-Fi yang sama, scan QR code dari terminal, lalu ubah alamat backend lewat ikon **Pengaturan (⚙)** ke `http://<IP-LAPTOP>:8000` (gunakan tombol **Tes Koneksi** sebelum menyimpan; pengaturan tersimpan otomatis via `AsyncStorage`).
- **Di Android Emulator:** Gunakan preset `http://10.0.2.2:8000`.
- **Di Browser Web:** Tekan `w` saat `expo start` berjalan dan gunakan `http://localhost:8000`. Mendukung kirim pesan dengan `Enter` (`Shift+Enter` untuk baris baru).
- **Mode Inspeksi NLP:** Aktifkan tombol **NLP** di header untuk melihat hasil normalisasi, stopword removal, *stemming* Sastrawi, intent terdeteksi, serta **Top-3 prediksi SVM**.

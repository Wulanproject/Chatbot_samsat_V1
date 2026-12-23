"""Automated API and NLP pipeline tests for Samsat Sumber Chatbot."""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import httpx

os.environ["TESTING"] = "1"

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.main import MAX_AUDIO_BYTES, app
from app.nlp.speech import SpeechUnrecognizedError, convert_to_pcm_wav


class ChatbotApiTestCase(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._lifespan_ctx = app.router.lifespan_context(app)
        await self._lifespan_ctx.__aenter__()
        transport = httpx.ASGITransport(app=app)
        self.client = httpx.AsyncClient(transport=transport, base_url="http://testserver")

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        await self._lifespan_ctx.__aexit__(None, None, None)

    async def test_health_endpoint(self) -> None:
        resp = await self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")
        self.assertTrue(data["model_loaded"])
        self.assertFalse(data["model_stale"])

    async def test_intents_and_metrics_endpoints(self) -> None:
        intents_resp = await self.client.get("/api/intents")
        self.assertEqual(intents_resp.status_code, 200)
        self.assertEqual(intents_resp.json()["total_intents"], 18)

        metrics_resp = await self.client.get("/api/metrics")
        self.assertEqual(metrics_resp.status_code, 200)
        self.assertGreaterEqual(metrics_resp.json()["test_accuracy"], 0.88)

    async def test_preprocess_endpoint_sastrawi(self) -> None:
        resp = await self.client.post(
            "/api/preprocess",
            json={"message": "Syarat memperpanjang STNK 5 tahunan ganti plat?"},
        )
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("panjang", data["stemmed_tokens"])
        self.assertIn("pelat", data["stemmed_tokens"])

    async def test_slang_trap_phrases_preserved(self) -> None:
        # 1. "jatuh tempo" must NOT become "hilang tempo"
        p1 = (
            await self.client.post(
                "/api/preprocess",
                json={"message": "bayar pajak sebelum jatuh tempo"},
            )
        ).json()
        self.assertNotIn("hilang", p1["stemmed_tokens"])
        self.assertIn("jatuh", p1["stemmed_tokens"])

        c1 = (
            await self.client.post(
                "/api/chat",
                json={"message": "apakah pajak bisa dibayar sebelum jatuh tempo"},
            )
        ).json()
        self.assertEqual(c1["intent"], "cek_pajak_dan_biaya")

        # 2. "lewat hp" must NOT become "lewat nomor"
        p2 = (
            await self.client.post(
                "/api/preprocess",
                json={"message": "cara cek pajak lewat hp"},
            )
        ).json()
        self.assertNotIn("nomor", p2["stemmed_tokens"])
        self.assertIn("hp", p2["stemmed_tokens"])

        c2 = (
            await self.client.post(
                "/api/chat",
                json={"message": "cara cek tagihan pajak lewat hp"},
            )
        ).json()
        self.assertEqual(c2["intent"], "cek_pajak_dan_biaya")

        c3 = (
            await self.client.post(
                "/api/chat",
                json={"message": "cara bayar pajak motor online lewat hp"},
            )
        ).json()
        self.assertEqual(c3["intent"], "bayar_pajak_online")

        # 3. "u/ e-ktp" must normalize properly before punctuation stripping
        p3 = (
            await self.client.post(
                "/api/preprocess",
                json={"message": "syarat u/ e-ktp pemilik"},
            )
        ).json()
        self.assertIn("untuk", p3["normalized"].split())
        self.assertIn("ktp", p3["normalized"].split())

        # 4. "antrean panjang" must NOT turn into "perpanjangan"
        p4 = (
            await self.client.post(
                "/api/preprocess",
                json={"message": "apakah antrean panjang di loket"},
            )
        ).json()
        self.assertNotIn("perpanjangan", p4["normalized"].split())

    async def test_five_core_samsat_services(self) -> None:
        cases = [
            ("mau bayar pajak motor 1 tahunan bawa apa aja?", "pajak_tahunan"),
            ("syarat perpanjang stnk 5 tahunan ganti kaleng plat nomor", "perpanjangan_5_tahunan"),
            ("baru beli motor bekas mau bbn balik nama syaratnya apa?", "balik_nama"),
            ("stnk motor saya hilang di jalan harus bawa berkas apa?", "stnk_hilang"),
            ("syarat cabut berkas mutasi keluar kabupaten cirebon", "mutasi_keluar"),
        ]
        for query, expected_intent in cases:
            with self.subTest(query=query):
                resp = await self.client.post("/api/chat", json={"message": query})
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(body["intent"], expected_intent)
                self.assertFalse(body["is_fallback"])
                self.assertGreater(body["confidence"], 0.25)

                if expected_intent == "perpanjangan_5_tahunan":
                    self.assertIn("BPKB asli / Surat Keterangan Leasing atau Bank", body["reply"])

    async def test_faq_wajib_pajak_intents(self) -> None:
        cases = [
            ("Samsat Sumber buka jam berapa?", "jam_operasional"),
            ("Apakah ada nomor WhatsApp Samsat Sumber?", "lokasi_samsat"),
            ("Berapa lama proses pelayanan di Samsat?", "waktu_dan_antrean"),
            ("Bagaimana cara cek pajak kendaraan?", "cek_pajak_dan_biaya"),
            ("Apakah bisa bayar pajak kendaraan secara online?", "bayar_pajak_online"),
            ("Kalau KTP hilang bagaimana?", "kendala_ktp_dan_perwakilan"),
            ("Bagaimana jika BPKB masih di leasing?", "kendala_bpkb_dan_dokumen"),
        ]
        for query, expected_intent in cases:
            with self.subTest(query=query):
                resp = await self.client.post("/api/chat", json={"message": query})
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(body["intent"], expected_intent)
                self.assertFalse(body["is_fallback"])

    async def test_input_validation_edge_cases(self) -> None:
        # Whitespace-only message -> 422
        r_ws = await self.client.post("/api/chat", json={"message": "   \n\t  "})
        self.assertEqual(r_ws.status_code, 422)

        # Too long message (> 1500 chars) -> 422
        r_long = await self.client.post("/api/chat", json={"message": "a" * 1501})
        self.assertEqual(r_long.status_code, 422)

        # Punctuation / emoji only -> fallback
        r_sym = await self.client.post("/api/chat", json={"message": "!!! ??? 😊"})
        self.assertEqual(r_sym.status_code, 200)
        self.assertTrue(r_sym.json()["is_fallback"])

    async def test_voice_chat_endpoint(self) -> None:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(b"\x00\x00" * 1600)

        with tempfile.TemporaryDirectory() as tmpdir:
            in_wav = Path(tmpdir) / "in.wav"
            out_wav = Path(tmpdir) / "out.wav"
            in_wav.write_bytes(buf.getvalue())
            convert_to_pcm_wav(in_wav, out_wav)
            self.assertTrue(out_wav.exists())
            self.assertGreater(out_wav.stat().st_size, 44)

        with patch(
            "app.main.transcribe_audio_bytes",
            return_value="apa syarat balik nama kendaraan",
        ):
            resp = await self.client.post(
                "/api/voice-chat",
                files={"audio": ("voice.m4a", buf.getvalue(), "audio/mp4")},
            )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["transcript"], "apa syarat balik nama kendaraan")
        self.assertEqual(body["intent"], "balik_nama")
        self.assertFalse(body["is_fallback"])

        with patch(
            "app.main.transcribe_audio_bytes",
            side_effect=SpeechUnrecognizedError("Suara belum terdengar jelas."),
        ):
            err_resp = await self.client.post(
                "/api/voice-chat",
                files={"audio": ("voice.m4a", b"dummy", "audio/mp4")},
            )
        self.assertEqual(err_resp.status_code, 422)

        # Oversized audio -> 413
        oversized = b"\x00" * (MAX_AUDIO_BYTES + 1)
        big_resp = await self.client.post(
            "/api/voice-chat",
            files={"audio": ("big.m4a", oversized, "audio/mp4")},
        )
        self.assertEqual(big_resp.status_code, 413)

    async def test_out_of_scope_fallback(self) -> None:
        oos_cases = [
            "siapa pemenang piala dunia sepakbola kemarin",
            "resep membuat nasi goreng spesial enak",
            "cara membuat sim c baru di polres",
        ]
        for query in oos_cases:
            with self.subTest(query=query):
                resp = await self.client.post("/api/chat", json={"message": query})
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(body["intent"], "fallback")
                self.assertTrue(body["is_fallback"])

    async def test_long_conversational_queries(self) -> None:
        in_scope_cases = [
            (
                "halo min saya mau nanya dong kemarin saya lupa cek tanggal di stnk ternyata minggu depan udah waktunya bayar pajak tahunan motor beat punya saya, nah rencananya saya mau datang sendiri ke samsat sumber pagi pagi sebelum berangkat kerja biar ga kesiangan, kira kira berkas apa aja yg harus disiapin?",
                "pajak_tahunan",
            ),
            (
                "assalamualaikum admin samsat sumber, saya warga kecamatan sumber mau curhat sedikit kemarin malam waktu pulang dari rumah saudara di kuningan hujan deras banget terus tas selempang saya kebuka di jalan pas nyampe rumah baru sadar dompet dan stnk motor saya jatuh entah dimana udah dicari ga ketemu, kalau mau urus stnk hilang syaratnya apa saja ya?",
                "stnk_hilang",
            ),
            (
                "selamat pagi admin saya punya mobil avanza punya orang tua yang plat nomornya habis bulan depan jadi harus ganti kaleng 5 tahunan tapi saya bingung soalnya denger denger katanya harus bawa mobilnya buat gesek nomor rangka sama bawa map segala macem, boleh dijelasin ulang syarat lengkap perpanjangan 5 tahunan?",
                "perpanjangan_5_tahunan",
            ),
            (
                "permisi pak bu admin saya kan baru aja beli motor second merek yamaha nmax tahun 2021 dari kenalan di facebook kemarin udah transaksi cash dan ada kuitansinya tapi masih atas nama pemilik lama orang cirebon juga, nah saya pengen segera balik nama ke nama saya sendiri biar ga repot nanti pas pajak 5 tahunan, proses dan syarat balik nama gimana?",
                "balik_nama",
            ),
            (
                "permisi admin mau konsul dong, motor honda scoopy saya kan belinya kredit lewat leasing adira selama 3 tahun dan sekarang cicilannya masih kurang 8 bulan lagi jadi bpkb masih dipegang leasing, tapi stnk udah masuk ganti plat 5 tahunan, apakah bisa urus tanpa bpkb asli?",
                "kendala_bpkb_dan_dokumen",
            ),
            (
                "halo admin saya pekerja pabrik shift malam di daerah plumbon jadi pagi pagi baru selesai kerja dan tidur dulu, kalau hari kamis atau jumat saya datang siang jam 1 an apakah loket pelayanan samsat sumber masih buka atau sudah tutup istirahat?",
                "jam_operasional",
            ),
        ]
        for query, expected_intent in in_scope_cases:
            with self.subTest(expected=expected_intent):
                resp = await self.client.post("/api/chat", json={"message": query})
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(body["intent"], expected_intent)
                self.assertFalse(body["is_fallback"])

        long_oos_cases = [
            "halo selamat pagi kemarin saya liburan bareng keluarga ke bandung dan menginap di hotel daerah dago, kira-kira rekomendasi tempat makan nasi goreng dan bakso enak di sekitar cirebon apa saja ya?",
            "permisi mau tanya nih kemarin saya beli laptop baru merk asus tapi setelah diinstal windows 11 kok layarnya sering kedip kedip biru, kira-kira cara memperbaiki error blue screen di komputer gimana ya?",
            "halo admin saya mau bikin paspor baru untuk rencana umroh bulan depan bersama orang tua saya dari bandara soekarno hatta, syarat pembuatan paspor di kantor imigrasi cirebon apa saja ya?",
        ]
        for query in long_oos_cases:
            with self.subTest(oos=query[:40]):
                resp = await self.client.post("/api/chat", json={"message": query})
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(body["intent"], "fallback")
                self.assertTrue(body["is_fallback"])

    async def test_medium_noisy_voice_queries(self) -> None:
        cases = [
            (
                "kemarin kan saya berpergian ke luar kota dan berpergian STNK saya jatuh dan hilang bagaimana ya",
                "stnk_hilang",
            ),
            (
                "kemarin saya habis dari luar kota terus pas pulang dompet sama stnk saya hilang gimana",
                "stnk_hilang",
            ),
            (
                "kemarin teman saya bilang pajak motor saya telat bayar gimana cara cek dendanya",
                "cek_pajak_dan_biaya",
            ),
        ]
        for query, expected_intent in cases:
            with self.subTest(query=query[:45]):
                resp = await self.client.post("/api/chat", json={"message": query})
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(body["intent"], expected_intent)
                self.assertFalse(body["is_fallback"])

    async def test_ganti_stnk_disambiguation(self) -> None:
        ambiguous_cases = [
            "saya mau ganti stnk",
            "ingin mengganti stnk motor",
            "syarat pergantian stnk",
        ]
        for query in ambiguous_cases:
            with self.subTest(ambiguous=query):
                resp = await self.client.post("/api/chat", json={"message": query})
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(body["intent"], "klarifikasi_ganti_stnk")
                self.assertFalse(body["is_fallback"])

        specific_cases = [
            ("syarat ganti stnk yang rusak", "stnk_hilang"),
            ("stnk motor saya hilang", "stnk_hilang"),
            ("syarat ganti plat 5 tahunan", "perpanjangan_5_tahunan"),
            ("bayar pajak tahunan motor", "pajak_tahunan"),
            ("ganti nama pemilik di stnk", "balik_nama"),
        ]
        for query, expected_intent in specific_cases:
            with self.subTest(specific=query):
                resp = await self.client.post("/api/chat", json={"message": query})
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertEqual(body["intent"], expected_intent)
                self.assertFalse(body["is_fallback"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

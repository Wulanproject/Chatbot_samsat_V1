"""Speech-to-Text helper for converting mobile/web audio recordings into Indonesian text."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
import speech_recognition as sr


class SpeechUnrecognizedError(Exception):
    """Raised when audio does not contain intelligible speech."""


class SpeechServiceError(Exception):
    """Raised when audio conversion or the speech recognition service fails."""


def convert_to_pcm_wav(input_path: Path, output_path: Path) -> None:
    """Converts any mobile/web audio format (m4a, 3gp, webm, ogg, wav) to 16kHz mono PCM WAV."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [
        ffmpeg_exe,
        "-y",
        "-i",
        str(input_path),
        "-ar",
        "16000",
        "-ac",
        "1",
        "-acodec",
        "pcm_s16le",
        str(output_path),
    ]
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=20,
        check=False,
    )
    if proc.returncode != 0 or not output_path.exists():
        err = proc.stderr.decode("utf-8", errors="ignore")
        raise SpeechServiceError(f"Gagal memproses format audio: {err[:200]}")


def transcribe_audio_bytes(
    audio_bytes: bytes,
    filename: str = "recording.m4a",
    language: str = "id-ID",
) -> str:
    """Transcribes raw audio bytes into Indonesian text using Google Web Speech."""
    if not audio_bytes:
        raise SpeechUnrecognizedError("File audio kosong. Silakan rekam ulang.")

    suffix = Path(filename).suffix or ".m4a"
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_dir = Path(tmpdir)
        raw_path = tmp_dir / f"input{suffix}"
        wav_path = tmp_dir / "converted.wav"
        raw_path.write_bytes(audio_bytes)

        convert_to_pcm_wav(raw_path, wav_path)

        recognizer = sr.Recognizer()
        with sr.AudioFile(str(wav_path)) as source:
            audio_data = recognizer.record(source)

        try:
            transcript = recognizer.recognize_google(audio_data, language=language)
        except sr.UnknownValueError as exc:
            raise SpeechUnrecognizedError(
                "Suara belum terdengar jelas. Silakan ulangi pertanyaan Anda."
            ) from exc
        except sr.RequestError as exc:
            raise SpeechServiceError(
                "Gagal terhubung ke layanan Speech-to-Text. Pastikan laptop/server terhubung ke internet."
            ) from exc

        cleaned = transcript.strip()
        if not cleaned:
            raise SpeechUnrecognizedError(
                "Tidak ada kata yang terdeteksi dari rekaman suara."
            )
        return cleaned

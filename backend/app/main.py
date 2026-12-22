"""FastAPI application for Samsat Sumber Kab. Cirebon Chatbot."""

from __future__ import annotations

import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from .nlp.classifier import IntentClassifier, PredictionResult
from .nlp.speech import (
    SpeechServiceError,
    SpeechUnrecognizedError,
    transcribe_audio_bytes,
)
from .schemas import (
    ChatRequest,
    ChatResponse,
    HealthResponse,
    IntentItem,
    IntentsListResponse,
    PreprocessingDetail,
    VoiceChatResponse,
)

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "app" / "data"
MODELS_DIR = BASE_DIR / "models"
LOGS_DIR = BASE_DIR / "logs"

DATASET_PATH = DATA_DIR / "dataset_intents.json"
SLANG_DICT_PATH = DATA_DIR / "slang_dict.json"
MODEL_PATH = MODELS_DIR / "svm_intent_model.joblib"
EVAL_REPORT_PATH = MODELS_DIR / "evaluation_report.json"
FALLBACK_LOG_PATH = LOGS_DIR / "fallback_queries.jsonl"

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MB
AUDIO_CHUNK_SIZE = 64 * 1024  # 64 KB

classifier: Optional[IntentClassifier] = None
evaluation_summary: Optional[Dict[str, Any]] = None


def _parse_cors_origins() -> tuple[list[str], bool]:
    raw = os.getenv("CORS_ORIGINS", "*").strip()
    if not raw or raw == "*":
        return ["*"], False
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    if not origins or "*" in origins:
        return ["*"], False
    return origins, True


def _log_fallback_query(query: str, intent: str, confidence: float, source: str) -> None:
    if os.getenv("TESTING") == "1":
        return
    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source": source,
            "query": query,
            "intent": intent,
            "confidence": confidence,
        }
        with FALLBACK_LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        logger.debug("Gagal menulis log fallback query.", exc_info=True)


async def _read_upload_limited(upload: UploadFile, max_bytes: int) -> bytes:
    total = 0
    chunks: list[bytes] = []
    while True:
        chunk = await upload.read(AUDIO_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(
                status_code=413,
                detail="Ukuran rekaman audio terlalu besar (maksimal 10 MB).",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global classifier, evaluation_summary
    classifier = IntentClassifier(
        dataset_path=DATASET_PATH,
        slang_dict_path=SLANG_DICT_PATH,
        model_path=MODEL_PATH if MODEL_PATH.exists() else None,
        confidence_threshold=0.35,
    )
    if EVAL_REPORT_PATH.exists():
        with EVAL_REPORT_PATH.open("r", encoding="utf-8") as f:
            evaluation_summary = json.load(f)
    yield


app = FastAPI(
    title="API Chatbot Layanan Administrasi Samsat Sumber Kabupaten Cirebon",
    description=(
        "Implementasi Stemming Sastrawi, TF-IDF, dan Support Vector Machine (SVM) "
        "untuk klasifikasi intent layanan administrasi kendaraan bermotor."
    ),
    version="1.1.0",
    lifespan=lifespan,
)

cors_origins, cors_allow_credentials = _parse_cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=cors_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", tags=["Info"])
def root() -> Dict[str, str]:
    return {
        "service": "Chatbot Samsat Sumber Kab. Cirebon API",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health", response_model=HealthResponse, tags=["Info"])
def health_check() -> HealthResponse:
    model_loaded = classifier is not None and classifier.pipeline is not None
    model_stale = bool(classifier is not None and classifier.is_model_stale)
    summary = None
    if evaluation_summary:
        summary = {
            "accuracy": evaluation_summary.get("test_accuracy"),
            "f1_macro": evaluation_summary.get("test_f1_macro"),
            "cv_accuracy_mean": evaluation_summary.get("cv_accuracy_mean"),
            "total_samples": evaluation_summary.get("total_samples"),
            "oos_rejection_rate": evaluation_summary.get("oos_rejection_rate"),
        }
    return HealthResponse(
        status="ok",
        service="Samsat Sumber Chatbot (Sastrawi + SVM)",
        model_loaded=model_loaded,
        model_stale=model_stale,
        model_metrics=summary,
    )


def _build_chat_fields(result: PredictionResult) -> Dict[str, Any]:
    return {
        "reply": result.response,
        "intent": result.intent,
        "label": result.label,
        "confidence": result.confidence,
        "is_fallback": result.is_fallback,
        "top_predictions": result.top_predictions,
        "preprocessing": PreprocessingDetail(**result.preprocessing.to_dict()),
    }


@app.post("/api/chat", response_model=ChatResponse, tags=["Chatbot"])
def chat(payload: ChatRequest) -> ChatResponse:
    if classifier is None or classifier.pipeline is None:
        raise HTTPException(
            status_code=503,
            detail="Model SVM belum dilatih/dimuat. Jalankan scripts/train_and_evaluate.py.",
        )

    result = classifier.predict(payload.message)
    if result.is_fallback:
        _log_fallback_query(payload.message, result.intent, result.confidence, source="text")
    return ChatResponse(**_build_chat_fields(result))


@app.post("/api/voice-chat", response_model=VoiceChatResponse, tags=["Chatbot"])
async def voice_chat(audio: UploadFile = File(...)) -> VoiceChatResponse:
    if classifier is None or classifier.pipeline is None:
        raise HTTPException(
            status_code=503,
            detail="Model SVM belum dilatih/dimuat. Jalankan scripts/train_and_evaluate.py.",
        )

    audio_bytes = await _read_upload_limited(audio, MAX_AUDIO_BYTES)

    try:
        transcript = await run_in_threadpool(
            transcribe_audio_bytes,
            audio_bytes,
            audio.filename or "recording.m4a",
            "id-ID",
        )
    except SpeechUnrecognizedError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SpeechServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    result = await run_in_threadpool(classifier.predict, transcript)
    if result.is_fallback:
        _log_fallback_query(transcript, result.intent, result.confidence, source="voice")
    return VoiceChatResponse(transcript=transcript, **_build_chat_fields(result))


@app.post("/api/preprocess", response_model=PreprocessingDetail, tags=["NLP Debug"])
def inspect_preprocessing(payload: ChatRequest) -> PreprocessingDetail:
    if classifier is None:
        raise HTTPException(status_code=503, detail="Preprocessor belum siap.")
    prep = classifier.preprocessor.process(payload.message)
    return PreprocessingDetail(**prep.to_dict())


@app.get("/api/intents", response_model=IntentsListResponse, tags=["Info"])
def list_intents() -> IntentsListResponse:
    if classifier is None:
        raise HTTPException(status_code=503, detail="Dataset belum dimuat.")
    items = [
        IntentItem(
            tag=tag,
            label=info["label"],
            sample_patterns=info["patterns"][:4],
        )
        for tag, info in classifier.intents_map.items()
    ]
    return IntentsListResponse(total_intents=len(items), intents=items)


@app.get("/api/metrics", tags=["Evaluasi Model"])
def get_metrics() -> Dict[str, Any]:
    if not EVAL_REPORT_PATH.exists():
        raise HTTPException(
            status_code=404,
            detail="Laporan evaluasi belum tersedia. Jalankan scripts/train_and_evaluate.py.",
        )
    with EVAL_REPORT_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)

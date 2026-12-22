"""FastAPI application for Samsat Sumber Kab. Cirebon Chatbot."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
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

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "app" / "data"
MODELS_DIR = BASE_DIR / "models"

DATASET_PATH = DATA_DIR / "dataset_intents.json"
SLANG_DICT_PATH = DATA_DIR / "slang_dict.json"
MODEL_PATH = MODELS_DIR / "svm_intent_model.joblib"
EVAL_REPORT_PATH = MODELS_DIR / "evaluation_report.json"

classifier: Optional[IntentClassifier] = None
evaluation_summary: Optional[Dict[str, Any]] = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global classifier, evaluation_summary
    classifier = IntentClassifier(
        dataset_path=DATASET_PATH,
        slang_dict_path=SLANG_DICT_PATH,
        model_path=MODEL_PATH if MODEL_PATH.exists() else None,
        confidence_threshold=0.25,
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
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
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
    summary = None
    if evaluation_summary:
        summary = {
            "accuracy": evaluation_summary.get("test_accuracy"),
            "f1_macro": evaluation_summary.get("test_f1_macro"),
            "cv_accuracy_mean": evaluation_summary.get("cv_accuracy_mean"),
            "total_samples": evaluation_summary.get("total_samples"),
        }
    return HealthResponse(
        status="ok",
        service="Samsat Sumber Chatbot (Sastrawi + SVM)",
        model_loaded=model_loaded,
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
    return ChatResponse(**_build_chat_fields(result))


@app.post("/api/voice-chat", response_model=VoiceChatResponse, tags=["Chatbot"])
async def voice_chat(audio: UploadFile = File(...)) -> VoiceChatResponse:
    if classifier is None or classifier.pipeline is None:
        raise HTTPException(
            status_code=503,
            detail="Model SVM belum dilatih/dimuat. Jalankan scripts/train_and_evaluate.py.",
        )

    audio_bytes = await audio.read()
    if len(audio_bytes) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Ukuran rekaman audio terlalu besar (maksimal 10 MB).")

    try:
        transcript = transcribe_audio_bytes(
            audio_bytes=audio_bytes,
            filename=audio.filename or "recording.m4a",
            language="id-ID",
        )
    except SpeechUnrecognizedError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SpeechServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    result = classifier.predict(transcript)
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

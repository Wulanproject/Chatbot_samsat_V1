"""Pydantic request and response schemas for the Chatbot API."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1500, description="Pesan pertanyaan dari pengguna")

    @field_validator("message")
    @classmethod
    def validate_non_empty_message(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Pesan tidak boleh kosong.")
        return stripped


class PreprocessingDetail(BaseModel):
    original: str
    case_folded: str
    cleaned: str
    normalized: str
    tokens: List[str]
    filtered_tokens: List[str]
    stemmed_tokens: List[str]
    final_text: str


class IntentScore(BaseModel):
    intent: str
    label: str
    confidence: float


class ChatResponse(BaseModel):
    reply: str
    intent: str
    label: str
    confidence: float
    is_fallback: bool
    top_predictions: List[IntentScore]
    preprocessing: PreprocessingDetail


class VoiceChatResponse(ChatResponse):
    transcript: str


class IntentItem(BaseModel):
    tag: str
    label: str
    sample_patterns: List[str]


class IntentsListResponse(BaseModel):
    total_intents: int
    intents: List[IntentItem]


class HealthResponse(BaseModel):
    status: str
    service: str
    model_loaded: bool
    model_stale: bool = False
    model_metrics: Optional[Dict[str, Any]] = None

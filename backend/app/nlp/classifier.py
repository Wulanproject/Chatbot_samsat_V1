"""SVM Intent Classifier with TF-IDF features and Sastrawi preprocessing."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline
from sklearn.svm import SVC

from .preprocessor import IndonesianTextPreprocessor, PreprocessingResult


@dataclass
class PredictionResult:
    """Structured output returned by IntentClassifier.predict."""

    intent: str
    label: str
    confidence: float
    is_fallback: bool
    response: str
    top_predictions: List[Dict[str, Any]]
    preprocessing: PreprocessingResult


class IntentClassifier:
    """Wraps TF-IDF + Support Vector Machine (SVM) for chatbot intent classification."""

    DEFAULT_FALLBACK_RESPONSE = (
        "Maaf, saya belum sepenuhnya memahami pertanyaan Anda.\n\n"
        "Saat ini saya dapat membantu informasi persyaratan **Samsat Sumber Kabupaten Cirebon** untuk:\n"
        "1. **Pajak Tahunan**\n"
        "2. **Perpanjangan STNK 5 Tahunan (Ganti Pelat)**\n"
        "3. **Balik Nama Kendaraan (BBN)**\n"
        "4. **STNK Hilang**\n"
        "5. **Mutasi Keluar**\n\n"
        "Silakan tuliskan ulang pertanyaan Anda atau pilih menu layanan yang tersedia."
    )

    def __init__(
        self,
        dataset_path: Path,
        slang_dict_path: Path,
        model_path: Optional[Path] = None,
        confidence_threshold: float = 0.25,
    ) -> None:
        self.dataset_path = dataset_path
        self.slang_dict_path = slang_dict_path
        self.model_path = model_path
        self.confidence_threshold = confidence_threshold

        self.preprocessor = IndonesianTextPreprocessor(slang_dict_path=slang_dict_path)
        self.intents_map: Dict[str, Dict[str, Any]] = {}
        self.pipeline: Optional[Pipeline] = None

        self._load_dataset_responses()
        if model_path and model_path.exists():
            self.load_model(model_path)

    def _load_dataset_responses(self) -> None:
        with self.dataset_path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        self.intents_map = {
            item["tag"]: {
                "label": item["label"],
                "response": item["response"],
                "patterns": item["patterns"],
            }
            for item in data["intents"]
        }

    @staticmethod
    def build_pipeline(
        kernel: str = "linear",
        c_value: float = 1.5,
        ngram_max: int = 2,
    ) -> Pipeline:
        return Pipeline(
            steps=[
                (
                    "tfidf",
                    TfidfVectorizer(
                        ngram_range=(1, ngram_max),
                        sublinear_tf=True,
                        min_df=1,
                    ),
                ),
                (
                    "svm",
                    SVC(
                        kernel=kernel,
                        C=c_value,
                        probability=True,
                        class_weight="balanced",
                        random_state=42,
                    ),
                ),
            ]
        )

    def load_model(self, model_path: Path) -> None:
        artifact = joblib.load(model_path)
        self.pipeline = artifact["pipeline"]
        if "confidence_threshold" in artifact:
            self.confidence_threshold = float(artifact["confidence_threshold"])

    def save_model(self, model_path: Path, metadata: Optional[Dict[str, Any]] = None) -> None:
        if self.pipeline is None:
            raise ValueError("Model pipeline has not been trained or loaded.")
        model_path.parent.mkdir(parents=True, exist_ok=True)
        artifact = {
            "pipeline": self.pipeline,
            "confidence_threshold": self.confidence_threshold,
            "metadata": metadata or {},
        }
        joblib.dump(artifact, model_path)

    def predict(self, text: str) -> PredictionResult:
        if self.pipeline is None:
            raise RuntimeError(
                "Model belum dimuat. Jalankan script training terlebih dahulu: "
                "`python scripts/train_and_evaluate.py`."
            )

        prep = self.preprocessor.process(text)
        processed_input = prep.final_text

        if not processed_input:
            return PredictionResult(
                intent="fallback",
                label="Tidak Dikenali",
                confidence=0.0,
                is_fallback=True,
                response=self.DEFAULT_FALLBACK_RESPONSE,
                top_predictions=[],
                preprocessing=prep,
            )

        # If no token/n-gram matches the trained TF-IDF vocabulary, reject as out-of-scope
        tfidf_step = self.pipeline.named_steps.get("tfidf")
        if tfidf_step is not None and tfidf_step.transform([processed_input]).nnz == 0:
            return PredictionResult(
                intent="fallback",
                label="Di Luar Cakupan / Tidak Dikenali",
                confidence=0.0,
                is_fallback=True,
                response=self.DEFAULT_FALLBACK_RESPONSE,
                top_predictions=[],
                preprocessing=prep,
            )

        probs = self.pipeline.predict_proba([processed_input])[0]
        classes = self.pipeline.classes_
        sorted_indices = np.argsort(probs)[::-1]

        top_predictions = [
            {
                "intent": str(classes[idx]),
                "label": self.intents_map.get(str(classes[idx]), {}).get("label", str(classes[idx])),
                "confidence": round(float(probs[idx]), 4),
            }
            for idx in sorted_indices[:3]
        ]

        best_idx = sorted_indices[0]
        best_intent = str(classes[best_idx])
        best_confidence = float(probs[best_idx])

        is_fallback = best_confidence < self.confidence_threshold
        if is_fallback:
            return PredictionResult(
                intent="fallback",
                label="Di Luar Cakupan / Tidak Yakin",
                confidence=round(best_confidence, 4),
                is_fallback=True,
                response=self.DEFAULT_FALLBACK_RESPONSE,
                top_predictions=top_predictions,
                preprocessing=prep,
            )

        intent_info = self.intents_map.get(best_intent, {})
        return PredictionResult(
            intent=best_intent,
            label=intent_info.get("label", best_intent),
            confidence=round(best_confidence, 4),
            is_fallback=False,
            response=intent_info.get("response", self.DEFAULT_FALLBACK_RESPONSE),
            top_predictions=top_predictions,
            preprocessing=prep,
        )

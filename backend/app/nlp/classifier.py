"""SVM Intent Classifier with TF-IDF features (word or hybrid word+char) and Sastrawi preprocessing."""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.svm import SVC

from .preprocessor import IndonesianTextPreprocessor, PreprocessingResult

logger = logging.getLogger(__name__)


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

    DEFAULT_MIN_VOCAB_COVERAGE = 0.45

    def __init__(
        self,
        dataset_path: Path,
        slang_dict_path: Path,
        model_path: Optional[Path] = None,
        confidence_threshold: float = 0.35,
        min_vocab_coverage: float = DEFAULT_MIN_VOCAB_COVERAGE,
    ) -> None:
        self.dataset_path = dataset_path
        self.slang_dict_path = slang_dict_path
        self.model_path = model_path
        self.confidence_threshold = confidence_threshold
        self.min_vocab_coverage = min_vocab_coverage

        self.current_data_hash = self.compute_data_hash(dataset_path, slang_dict_path)
        self.is_model_stale = False
        self.model_metadata: Dict[str, Any] = {}

        self.preprocessor = IndonesianTextPreprocessor(slang_dict_path=slang_dict_path)
        self.intents_map: Dict[str, Dict[str, Any]] = {}
        self.pipeline: Optional[Pipeline] = None

        self._load_dataset_responses()
        if model_path and model_path.exists():
            self.load_model(model_path)

    @staticmethod
    def compute_data_hash(dataset_path: Path, slang_dict_path: Path) -> str:
        """Computes a combined SHA-256 digest of the intent dataset and slang dictionary."""
        hasher = hashlib.sha256()
        for path in (dataset_path, slang_dict_path):
            if path.exists():
                hasher.update(path.read_bytes())
            hasher.update(b"\x00")
        return hasher.hexdigest()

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
        use_char_ngrams: bool = False,
    ) -> Pipeline:
        if use_char_ngrams:
            vectorizer_step = (
                "features",
                FeatureUnion(
                    [
                        (
                            "word",
                            TfidfVectorizer(
                                ngram_range=(1, ngram_max),
                                sublinear_tf=True,
                                min_df=1,
                            ),
                        ),
                        (
                            "char",
                            TfidfVectorizer(
                                analyzer="char_wb",
                                ngram_range=(3, 5),
                                sublinear_tf=True,
                                min_df=2,
                                max_features=4000,
                            ),
                        ),
                    ]
                ),
            )
        else:
            vectorizer_step = (
                "tfidf",
                TfidfVectorizer(
                    ngram_range=(1, ngram_max),
                    sublinear_tf=True,
                    min_df=1,
                ),
            )

        return Pipeline(
            steps=[
                vectorizer_step,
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
        self.model_metadata = artifact.get("metadata", {}) or {}
        if "confidence_threshold" in artifact:
            self.confidence_threshold = float(artifact["confidence_threshold"])

        saved_hash = self.model_metadata.get("data_hash")
        self.is_model_stale = saved_hash != self.current_data_hash
        if self.is_model_stale:
            logger.warning(
                "Model SVM (%s) tidak sinkron dengan dataset_intents.json atau slang_dict.json. "
                "Jalankan scripts/train_and_evaluate.py untuk melatih ulang model.",
                model_path,
            )

    def save_model(self, model_path: Path, metadata: Optional[Dict[str, Any]] = None) -> None:
        if self.pipeline is None:
            raise ValueError("Model pipeline has not been trained or loaded.")
        model_path.parent.mkdir(parents=True, exist_ok=True)
        payload_metadata = dict(metadata or {})
        payload_metadata.setdefault("data_hash", self.current_data_hash)
        artifact = {
            "pipeline": self.pipeline,
            "confidence_threshold": self.confidence_threshold,
            "metadata": payload_metadata,
        }
        joblib.dump(artifact, model_path)
        self.model_metadata = payload_metadata
        self.is_model_stale = False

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

        # Check vocabulary overlap & OOV coverage for both standard TF-IDF and hybrid FeatureUnion pipelines
        tfidf_step = self.pipeline.named_steps.get("tfidf")
        features_step = self.pipeline.named_steps.get("features")
        word_vec = None
        zero_word_overlap = False

        if tfidf_step is not None:
            word_vec = tfidf_step
            if tfidf_step.transform([processed_input]).nnz == 0:
                return PredictionResult(
                    intent="fallback",
                    label="Di Luar Cakupan / Tidak Dikenali",
                    confidence=0.0,
                    is_fallback=True,
                    response=self.DEFAULT_FALLBACK_RESPONSE,
                    top_predictions=[],
                    preprocessing=prep,
                )
        elif features_step is not None:
            if features_step.transform([processed_input]).nnz == 0:
                return PredictionResult(
                    intent="fallback",
                    label="Di Luar Cakupan / Tidak Dikenali",
                    confidence=0.0,
                    is_fallback=True,
                    response=self.DEFAULT_FALLBACK_RESPONSE,
                    top_predictions=[],
                    preprocessing=prep,
                )
            transformers = dict(getattr(features_step, "transformer_list", []))
            word_vec = transformers.get("word")
            if word_vec is not None and word_vec.transform([processed_input]).nnz == 0:
                zero_word_overlap = True

        # OOV coverage guard: reject 3+ token queries where < 45% of tokens appear in the domain vocabulary
        if word_vec is not None and hasattr(word_vec, "vocabulary_"):
            tokens = processed_input.split()
            if len(tokens) >= 3:
                vocab = word_vec.vocabulary_
                matched_tokens = sum(1 for tok in tokens if tok in vocab)
                vocab_coverage = matched_tokens / len(tokens)
                if vocab_coverage < self.min_vocab_coverage:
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

        # If no known word matched (hybrid char n-gram only), require higher confidence to pass typos
        effective_threshold = (
            max(self.confidence_threshold, 0.55)
            if zero_word_overlap
            else self.confidence_threshold
        )

        is_fallback = best_confidence < effective_threshold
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

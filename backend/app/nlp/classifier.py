"""SVM Intent Classifier with TF-IDF features (word or hybrid word+char), Sastrawi preprocessing,
and multi-clause/window focus scoring for long conversational queries."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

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

    OPENER_WORDS: Set[str] = {
        "halo",
        "hai",
        "hello",
        "hi",
        "assalamualaikum",
        "assalamu",
        "alaikum",
        "selamat",
        "pagi",
        "siang",
        "sore",
        "malam",
        "permisi",
        "punten",
        "maaf",
        "admin",
        "bot",
        "chatbot",
        "tanya",
        "nanya",
        "curhat",
        "sedikit",
        "konsul",
        "konsultasi",
        "tolong",
        "bantu",
        "mohon",
        "info",
    }

    CONVERSATIONAL_INTENTS: Set[str] = {"salam", "terima_kasih"}

    QUESTION_CUE_WORDS: Set[str] = {
        "apa",
        "bagaimana",
        "berapa",
        "syarat",
        "kapan",
        "mana",
        "boleh",
        "dapat",
        "wajib",
        "harus",
        "prosedur",
        "cara",
        "biaya",
        "denda",
        "berkas",
        "dokumen",
    }

    CLAUSE_SPLIT_RE = re.compile(
        r"[.!?\n;,]+|\b(?:kalau|kalo|klo|kira[\s-]?kira|apakah|bagaimana|gimana|berapa|apa\s+saja|nah|jadi|tetapi|tapi|sementara|masalahnya|rencananya|soalnya|karena)\b",
        flags=re.IGNORECASE,
    )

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
        """Computes a cross-platform (LF-normalized) SHA-256 digest of the dataset and slang dict."""
        hasher = hashlib.sha256()
        for path in (dataset_path, slang_dict_path):
            if path.exists():
                normalized = path.read_text(encoding="utf-8").replace("\r\n", "\n")
                hasher.update(normalized.encode("utf-8"))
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

    def _get_vectorizers(self) -> tuple[Any, Any, Any]:
        """Returns (tfidf_step, features_step, word_vec) from the active pipeline."""
        assert self.pipeline is not None
        tfidf_step = self.pipeline.named_steps.get("tfidf")
        features_step = self.pipeline.named_steps.get("features")
        word_vec = None
        if tfidf_step is not None:
            word_vec = tfidf_step
        elif features_step is not None:
            transformers = dict(getattr(features_step, "transformer_list", []))
            word_vec = transformers.get("word")
        return tfidf_step, features_step, word_vec

    @classmethod
    def _strip_leading_openers(cls, tokens: List[str]) -> List[str]:
        i = 0
        while i < len(tokens) and tokens[i] in cls.OPENER_WORDS:
            i += 1
        remaining = tokens[i:]
        return remaining if len(remaining) >= 3 else tokens

    def _build_top_predictions(self, probs: np.ndarray) -> List[Dict[str, Any]]:
        assert self.pipeline is not None
        classes = self.pipeline.classes_
        sorted_indices = np.argsort(probs)[::-1]
        return [
            {
                "intent": str(classes[idx]),
                "label": self.intents_map.get(str(classes[idx]), {}).get("label", str(classes[idx])),
                "confidence": round(float(probs[idx]), 4),
            }
            for idx in sorted_indices[:3]
        ]

    def _score_span(
        self,
        stemmed_text: str,
        vocab: Optional[Dict[str, int]],
        is_question_focus: bool = False,
    ) -> Optional[Dict[str, Any]]:
        assert self.pipeline is not None
        tokens = stemmed_text.split()
        if not tokens:
            return None

        if vocab is not None:
            matched = sum(1 for tok in tokens if tok in vocab)
            cov = matched / len(tokens)
        else:
            matched = len(tokens)
            cov = 1.0

        probs = self.pipeline.predict_proba([stemmed_text])[0]
        best_idx = int(np.argmax(probs))
        intent = str(self.pipeline.classes_[best_idx])
        conf = float(probs[best_idx])

        return {
            "text": stemmed_text,
            "intent": intent,
            "conf": conf,
            "matched": matched,
            "total": len(tokens),
            "cov": cov,
            "is_question_focus": is_question_focus,
            "probs": probs,
        }

    def _predict_long_query(
        self,
        raw_text: str,
        full_tokens: List[str],
        vocab: Optional[Dict[str, int]],
        prep: PreprocessingResult,
    ) -> PredictionResult:
        """Extracts focused clauses and sliding windows from long conversational messages."""
        stripped_full = self._strip_leading_openers(full_tokens)
        full_scored = self._score_span(" ".join(stripped_full), vocab, is_question_focus=False)

        full_top_intent: Optional[str] = None
        if full_scored is not None and full_scored["intent"] not in self.CONVERSATIONAL_INTENTS:
            if full_scored["matched"] >= 4 and (full_scored["cov"] >= 0.45 or full_scored["matched"] >= 6):
                full_top_intent = str(full_scored["intent"])
                # Fast path: trust full greeting-stripped text when it already predicts a substantive intent strongly
                if full_scored["conf"] >= 0.55:
                    intent_info = self.intents_map.get(full_top_intent, {})
                    return PredictionResult(
                        intent=full_top_intent,
                        label=intent_info.get("label", full_top_intent),
                        confidence=round(float(full_scored["conf"]), 4),
                        is_fallback=False,
                        response=intent_info.get("response", self.DEFAULT_FALLBACK_RESPONSE),
                        top_predictions=self._build_top_predictions(full_scored["probs"]),
                        preprocessing=prep,
                    )

        candidates: List[Dict[str, Any]] = []
        if full_scored is not None and full_scored["matched"] >= 4:
            if full_scored["cov"] >= 0.45 or full_scored["matched"] >= 6:
                candidates.append(full_scored)

        # 1. Clause-level candidates split by punctuation and Indonesian discourse pivots
        raw_clauses = [seg.strip() for seg in self.CLAUSE_SPLIT_RE.split(raw_text) if seg and seg.strip()]
        has_qmark = "?" in raw_text
        clause_entries: List[tuple[str, str, bool]] = []
        for idx_cl, raw_cl in enumerate(raw_clauses):
            st_cl = self.preprocessor.process(raw_cl).final_text
            if not st_cl:
                continue
            cl_toks = st_cl.split()
            is_focus = (
                (has_qmark and "?" in raw_cl)
                or (idx_cl >= len(raw_clauses) - 2)
                or any(tok in self.QUESTION_CUE_WORDS for tok in cl_toks)
            )
            clause_entries.append((raw_cl, st_cl, is_focus))

        for idx_cl, (_raw_cl, st_cl, is_focus) in enumerate(clause_entries):
            toks = self._strip_leading_openers(st_cl.split())
            if len(toks) >= 3:
                sc = self._score_span(" ".join(toks), vocab, is_question_focus=is_focus)
                if sc and sc["matched"] >= 3 and sc["cov"] >= self.min_vocab_coverage:
                    candidates.append(sc)
            if idx_cl + 1 < len(clause_entries):
                _next_raw, next_st, next_focus = clause_entries[idx_cl + 1]
                pair_toks = self._strip_leading_openers((st_cl + " " + next_st).split())
                if len(pair_toks) >= 3:
                    sc_p = self._score_span(
                        " ".join(pair_toks),
                        vocab,
                        is_question_focus=(is_focus or next_focus),
                    )
                    if sc_p and sc_p["matched"] >= 3 and sc_p["cov"] >= self.min_vocab_coverage:
                        candidates.append(sc_p)

        # 2. Multi-scale sliding windows + tail window
        for win_size, stride, min_matched in ((7, 3, 3), (10, 5, 4)):
            for start in range(0, max(1, len(stripped_full) - win_size + 1), stride):
                win_toks = stripped_full[start : start + win_size]
                if len(win_toks) < 4:
                    continue
                is_focus = (start + win_size) >= len(stripped_full) or any(
                    tok in self.QUESTION_CUE_WORDS for tok in win_toks
                )
                sc_w = self._score_span(" ".join(win_toks), vocab, is_question_focus=is_focus)
                if sc_w and sc_w["matched"] >= min_matched and sc_w["cov"] >= 0.50:
                    candidates.append(sc_w)

        tail_toks = stripped_full[-12:]
        sc_tail = self._score_span(" ".join(tail_toks), vocab, is_question_focus=True)
        if sc_tail and sc_tail["matched"] >= 4 and sc_tail["cov"] >= self.min_vocab_coverage:
            candidates.append(sc_tail)

        # 3. Domain-filtered tokens (only when enough known words and another candidate already matched)
        if vocab is not None and candidates:
            domain_only = [
                tok for tok in stripped_full if tok in vocab and tok not in self.OPENER_WORDS
            ]
            if len(domain_only) >= 5 and (len(domain_only) / len(stripped_full)) >= 0.35:
                sc_dom = self._score_span(" ".join(domain_only), vocab, is_question_focus=False)
                if sc_dom is not None:
                    candidates.append(sc_dom)

        if not candidates:
            return PredictionResult(
                intent="fallback",
                label="Di Luar Cakupan / Tidak Dikenali",
                confidence=0.0,
                is_fallback=True,
                response=self.DEFAULT_FALLBACK_RESPONSE,
                top_predictions=[],
                preprocessing=prep,
            )

        def rank_score(item: Dict[str, Any]) -> float:
            score = float(item["conf"])
            if item["is_question_focus"]:
                score += 0.08
            if full_top_intent and item["intent"] == full_top_intent:
                score += 0.05
            return score

        substantive = [
            item
            for item in candidates
            if item["intent"] not in self.CONVERSATIONAL_INTENTS
            and item["conf"] >= self.confidence_threshold
        ]
        if not substantive:
            best_any = max(candidates, key=rank_score)
            return PredictionResult(
                intent="fallback",
                label="Di Luar Cakupan / Tidak Yakin",
                confidence=round(float(best_any["conf"]), 4),
                is_fallback=True,
                response=self.DEFAULT_FALLBACK_RESPONSE,
                top_predictions=self._build_top_predictions(best_any["probs"]),
                preprocessing=prep,
            )

        best = max(substantive, key=rank_score)
        best_intent = str(best["intent"])
        best_confidence = float(best["conf"])
        intent_info = self.intents_map.get(best_intent, {})
        return PredictionResult(
            intent=best_intent,
            label=intent_info.get("label", best_intent),
            confidence=round(best_confidence, 4),
            is_fallback=False,
            response=intent_info.get("response", self.DEFAULT_FALLBACK_RESPONSE),
            top_predictions=self._build_top_predictions(best["probs"]),
            preprocessing=prep,
        )

    def _rescue_medium_query(
        self,
        tokens: List[str],
        vocab: Optional[Dict[str, int]],
        full_top_intent: Optional[str],
        prep: PreprocessingResult,
    ) -> Optional[PredictionResult]:
        """Slides 4- and 5-token windows on noisy medium-length (6-10 token) queries."""
        if len(tokens) < 6:
            return None

        stripped = self._strip_leading_openers(tokens)
        candidates: List[Dict[str, Any]] = []

        for win_size, min_matched, min_cov, min_conf in (
            (4, 3, 0.75, 0.50),
            (5, 3, 0.60, 0.48),
        ):
            if len(stripped) < win_size:
                continue
            for start in range(0, len(stripped) - win_size + 1):
                win_toks = stripped[start : start + win_size]
                sc = self._score_span(
                    " ".join(win_toks),
                    vocab,
                    is_question_focus=(start + win_size >= len(stripped)),
                )
                if (
                    sc is not None
                    and sc["intent"] not in self.CONVERSATIONAL_INTENTS
                    and sc["matched"] >= min_matched
                    and sc["cov"] >= min_cov
                    and sc["conf"] >= min_conf
                ):
                    candidates.append(sc)

        if not candidates:
            return None

        def rank_score(item: Dict[str, Any]) -> float:
            score = float(item["conf"])
            if item["is_question_focus"]:
                score += 0.05
            if full_top_intent and item["intent"] == full_top_intent:
                score += 0.05
            return score

        best = max(candidates, key=rank_score)
        best_intent = str(best["intent"])
        intent_info = self.intents_map.get(best_intent, {})
        return PredictionResult(
            intent=best_intent,
            label=intent_info.get("label", best_intent),
            confidence=round(float(best["conf"]), 4),
            is_fallback=False,
            response=intent_info.get("response", self.DEFAULT_FALLBACK_RESPONSE),
            top_predictions=self._build_top_predictions(best["probs"]),
            preprocessing=prep,
        )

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

        tfidf_step, features_step, word_vec = self._get_vectorizers()
        vocab = word_vec.vocabulary_ if (word_vec is not None and hasattr(word_vec, "vocabulary_")) else None
        full_tokens = processed_input.split()

        # Long conversational queries (> 10 stemmed tokens): extract focused clauses/windows
        if len(full_tokens) > 10:
            return self._predict_long_query(text, full_tokens, vocab, prep)

        # Short/medium queries (<= 10 stemmed tokens)
        target_tokens = (
            self._strip_leading_openers(full_tokens)
            if len(full_tokens) >= 5
            else full_tokens
        )
        target_text = " ".join(target_tokens).strip() or processed_input
        zero_word_overlap = False

        if tfidf_step is not None:
            if tfidf_step.transform([target_text]).nnz == 0:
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
            if features_step.transform([target_text]).nnz == 0:
                return PredictionResult(
                    intent="fallback",
                    label="Di Luar Cakupan / Tidak Dikenali",
                    confidence=0.0,
                    is_fallback=True,
                    response=self.DEFAULT_FALLBACK_RESPONSE,
                    top_predictions=[],
                    preprocessing=prep,
                )
            if word_vec is not None and word_vec.transform([target_text]).nnz == 0:
                zero_word_overlap = True

        # OOV coverage guard: reject 3+ token queries where < 45% of tokens appear in domain vocabulary
        if vocab is not None and len(target_tokens) >= 3:
            matched_tokens = sum(1 for tok in target_tokens if tok in vocab)
            vocab_coverage = matched_tokens / len(target_tokens)
            if vocab_coverage < self.min_vocab_coverage:
                rescued = self._rescue_medium_query(full_tokens, vocab, None, prep)
                if rescued is not None:
                    return rescued
                return PredictionResult(
                    intent="fallback",
                    label="Di Luar Cakupan / Tidak Dikenali",
                    confidence=0.0,
                    is_fallback=True,
                    response=self.DEFAULT_FALLBACK_RESPONSE,
                    top_predictions=[],
                    preprocessing=prep,
                )

        probs = self.pipeline.predict_proba([target_text])[0]
        classes = self.pipeline.classes_
        sorted_indices = np.argsort(probs)[::-1]
        top_predictions = self._build_top_predictions(probs)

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
        if is_fallback or best_intent in self.CONVERSATIONAL_INTENTS:
            full_hint = (
                best_intent
                if (best_intent not in self.CONVERSATIONAL_INTENTS and not zero_word_overlap)
                else None
            )
            rescued = self._rescue_medium_query(full_tokens, vocab, full_hint, prep)
            if rescued is not None:
                return rescued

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

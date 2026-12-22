"""Text preprocessing pipeline using Sastrawi Stemming for Indonesian."""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set

from Sastrawi.Stemmer.StemmerFactory import StemmerFactory
from Sastrawi.StopWordRemover.StopWordRemoverFactory import StopWordRemoverFactory


@dataclass
class PreprocessingResult:
    """Stores intermediate and final outputs of the Indonesian NLP pipeline."""

    original: str
    case_folded: str
    cleaned: str
    normalized: str
    tokens: List[str]
    filtered_tokens: List[str]
    stemmed_tokens: List[str]
    final_text: str

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


class IndonesianTextPreprocessor:
    """Implements Case Folding, Cleaning, Normalization, Tokenizing, Stopword Removal, and Sastrawi Stemming."""

    # Domain-critical words that must be preserved even if present in general stopword lists
    DOMAIN_KEEP_WORDS: Set[str] = {
        "apa",
        "tidak",
        "harus",
        "wajib",
        "bisa",
        "dapat",
        "jika",
        "kalau",
        "keluar",
        "baru",
        "hilang",
        "lima",
        "satu",
        "dua",
        "ulang",
        "asli",
        "mana",
        "berapa",
        "bawa",
        "membawa",
        "lama",
        "tanpa",
        "datang",
        "hari",
        "sebelum",
        "boleh",
        "ada",
        "kapan",
        "bagaimana",
        "kenapa",
        "masih",
        "orang",
        "lain",
    }

    def __init__(self, slang_dict_path: Optional[Path] = None) -> None:
        stemmer_factory = StemmerFactory()
        self.stemmer = stemmer_factory.create_stemmer()

        stopword_factory = StopWordRemoverFactory()
        default_stopwords = set(stopword_factory.get_stop_words())
        self.stopwords: Set[str] = default_stopwords - self.DOMAIN_KEEP_WORDS

        self.slang_dict: Dict[str, str] = {}
        if slang_dict_path and slang_dict_path.exists():
            with slang_dict_path.open("r", encoding="utf-8") as f:
                self.slang_dict = json.load(f)

        # Sort multi-word slang phrases longest-first so phrase replacements apply before single words
        self._phrase_patterns = [
            (re.compile(rf"\b{re.escape(k)}\b"), v)
            for k, v in sorted(self.slang_dict.items(), key=lambda x: -len(x[0]))
            if " " in k
        ]

    @staticmethod
    def case_folding(text: str) -> str:
        return text.lower().strip()

    @staticmethod
    def clean_text(text: str) -> str:
        # Remove URLs first, then normalize symbol-containing abbreviations before stripping punctuation
        text = re.sub(r"https?://\S+|www\.\S+", " ", text)
        text = re.sub(r"(?<!\w)u/(?=\s|$)", " untuk ", text)
        text = re.sub(r"\be-ktp\b", "ktp", text)
        text = re.sub(r"[^a-z0-9\s]", " ", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    def normalize_slang(self, text: str) -> str:
        normalized = text
        for pattern, replacement in self._phrase_patterns:
            normalized = pattern.sub(replacement, normalized)

        tokens = normalized.split()
        mapped_tokens: List[str] = []
        for token in tokens:
            if token in self.slang_dict:
                rep = self.slang_dict[token].strip()
                if rep:
                    mapped_tokens.extend(rep.split())
            else:
                mapped_tokens.append(token)
        return " ".join(mapped_tokens).strip()

    @staticmethod
    def tokenize(text: str) -> List[str]:
        return [tok for tok in text.split() if tok]

    def remove_stopwords(self, tokens: List[str]) -> List[str]:
        return [tok for tok in tokens if tok not in self.stopwords]

    def stem_tokens(self, tokens: List[str]) -> List[str]:
        return [self.stemmer.stem(tok) for tok in tokens]

    def process(self, text: str, use_stemming: bool = True) -> PreprocessingResult:
        case_folded = self.case_folding(text)
        cleaned = self.clean_text(case_folded)
        normalized = self.normalize_slang(cleaned)
        tokens = self.tokenize(normalized)
        filtered_tokens = self.remove_stopwords(tokens)

        # Fallback if all tokens were removed (e.g., short greetings or stopwords-only input)
        if not filtered_tokens and tokens:
            filtered_tokens = tokens

        stemmed_tokens = (
            self.stem_tokens(filtered_tokens) if use_stemming else list(filtered_tokens)
        )
        final_text = " ".join(stemmed_tokens).strip()

        return PreprocessingResult(
            original=text,
            case_folded=case_folded,
            cleaned=cleaned,
            normalized=normalized,
            tokens=tokens,
            filtered_tokens=filtered_tokens,
            stemmed_tokens=stemmed_tokens,
            final_text=final_text,
        )

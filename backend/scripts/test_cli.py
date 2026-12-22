"""Interactive CLI tester to inspect Sastrawi preprocessing and SVM classification."""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.nlp.classifier import IntentClassifier

DATA_DIR = BACKEND_DIR / "app" / "data"
MODEL_PATH = BACKEND_DIR / "models" / "svm_intent_model.joblib"


def main() -> None:
    classifier = IntentClassifier(
        dataset_path=DATA_DIR / "dataset_intents.json",
        slang_dict_path=DATA_DIR / "slang_dict.json",
        model_path=MODEL_PATH,
    )

    sample_queries = [
        "halo admin samsat sumber",
        "syarat bayar pajak motor 1 tahunan apa aja ya?",
        "mau ganti kaleng plat nomor 5 tahunan bawa apa?",
        "baru beli motor bekas mau bbn syaratnya gimana?",
        "stnk motor saya hilang di jalan, harus urus apa?",
        "kalau mau cabut berkas mutasi keluar cirebon syaratnya apa?",
    ]

    print("=== UJI COBA OTOMATIS PREPROCESSING SASTRAWI & SVM ===")
    for q in sample_queries:
        res = classifier.predict(q)
        print(f"\nPertanyaan : {q}")
        print(f"Normalized : {res.preprocessing.normalized}")
        print(f"Stemmed    : {res.preprocessing.final_text}")
        print(f"Intent     : {res.intent} ({res.confidence * 100:.2f}%)")

    print("\nKetik pertanyaan Anda (atau 'exit' untuk keluar):")
    while True:
        try:
            user_input = input("\nAnda > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not user_input or user_input.lower() in {"exit", "quit"}:
            break
        res = classifier.predict(user_input)
        print(f"[Sastrawi Stemmed] : {res.preprocessing.final_text}")
        print(f"[SVM Intent]       : {res.intent} (confidence: {res.confidence * 100:.2f}%)")
        print(f"Bot >\n{res.response}")


if __name__ == "__main__":
    main()

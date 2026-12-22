"""Training and evaluation script for Samsat Sumber Chatbot (Sastrawi + TF-IDF + SVM).

Generates:
- models/svm_intent_model.joblib
- models/evaluation_report.json
- models/confusion_matrix.png
- models/stemming_comparison.png
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.nlp.classifier import IntentClassifier
from app.nlp.preprocessor import IndonesianTextPreprocessor

DATA_DIR = BACKEND_DIR / "app" / "data"
MODELS_DIR = BACKEND_DIR / "models"
DATASET_PATH = DATA_DIR / "dataset_intents.json"
SLANG_PATH = DATA_DIR / "slang_dict.json"
MODEL_PATH = MODELS_DIR / "svm_intent_model.joblib"
REPORT_PATH = MODELS_DIR / "evaluation_report.json"
CM_PLOT_PATH = MODELS_DIR / "confusion_matrix.png"
COMP_PLOT_PATH = MODELS_DIR / "stemming_comparison.png"

OUT_OF_SCOPE_QUERIES: List[str] = [
    "siapa pemenang piala dunia sepakbola kemarin",
    "resep membuat nasi goreng spesial enak",
    "bagaimana cuaca di cirebon hari ini",
    "cara memperpanjang sim c di polres",
    "syarat membuat paspor baru di kantor imigrasi",
    "cara bayar tagihan listrik pln lewat m banking",
    "berapa harga motor honda beat bekas sekarang",
    "rekomendasi hotel dekat stasiun cirebon",
    "jadwal kereta api cirebon jakarta besok pagi",
    "cara daftar bpjs kesehatan secara online",
    "berapa tarif tol cipali dari jakarta ke cirebon",
    "siapa presiden indonesia tahun 2024",
    "cara membayar pajak bumi dan bangunan pbb rumah",
    "apa obat yang ampuh untuk sakit kepala dan flu",
    "lowongan kerja programmer python remote terbaru",
]


def load_samples(dataset_path: Path) -> pd.DataFrame:
    with dataset_path.open("r", encoding="utf-8") as f:
        raw = json.load(f)

    rows: List[Dict[str, str]] = []
    for intent in raw["intents"]:
        tag = intent["tag"]
        label = intent["label"]
        for pattern in intent["patterns"]:
            rows.append({"text": pattern, "intent": tag, "label": label})
    return pd.DataFrame(rows)


def plot_confusion_matrix(
    y_true: List[str],
    y_pred: List[str],
    labels: List[str],
    title: str,
    output_path: Path,
) -> None:
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    plt.figure(figsize=(12, 9))
    sns.heatmap(
        cm,
        annot=True,
        fmt="d",
        cmap="Blues",
        xticklabels=labels,
        yticklabels=labels,
        cbar_kws={"label": "Jumlah Sampel"},
    )
    plt.title(title, fontsize=13, fontweight="bold", pad=14)
    plt.xlabel("Prediksi Model", fontsize=11)
    plt.ylabel("Label Aktual", fontsize=11)
    plt.xticks(rotation=35, ha="right", fontsize=9)
    plt.yticks(rotation=0, fontsize=9)
    plt.tight_layout()
    plt.savefig(output_path, dpi=180)
    plt.close()


def plot_ablation_comparison(results: List[Dict[str, Any]], output_path: Path) -> None:
    df_res = pd.DataFrame(results)
    fig, ax = plt.subplots(figsize=(9.5, 5.2))
    x = np.arange(len(df_res))
    width = 0.35

    bars1 = ax.bar(
        x - width / 2,
        df_res["test_accuracy"] * 100,
        width,
        label="Test Accuracy (%)",
        color="#1d4ed8",
    )
    bars2 = ax.bar(
        x + width / 2,
        df_res["cv_accuracy_mean"] * 100,
        width,
        label="5-Fold CV Accuracy (%)",
        color="#0ea5e9",
    )

    ax.set_ylabel("Akurasi (%)")
    ax.set_title(
        "Perbandingan Preprocessing Sastrawi, Fitur N-Gram & Kernel SVM",
        fontsize=12,
        fontweight="bold",
        pad=12,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(df_res["scenario"], rotation=15, ha="right", fontsize=8.5)
    ax.set_ylim(0, 114)
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)

    for bar in list(bars1) + list(bars2):
        h = bar.get_height()
        ax.annotate(
            f"{h:.1f}%",
            xy=(bar.get_x() + bar.get_width() / 2, h),
            xytext=(0, 3),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8,
        )

    plt.tight_layout()
    plt.savefig(output_path, dpi=180)
    plt.close()


def calibrate_threshold(
    eval_classifier: IntentClassifier,
    X_test_raw: List[str],
    y_test: List[str],
    oos_queries: List[str],
) -> Tuple[float, Dict[str, Any]]:
    """Selects confidence threshold balancing in-scope accuracy and OOS rejection."""
    candidate_thresholds = [0.35, 0.40]
    best_thresh = 0.35
    best_score = -1.0
    best_stats: Dict[str, Any] = {}
    sweep: List[Dict[str, Any]] = []

    for thresh in candidate_thresholds:
        eval_classifier.confidence_threshold = thresh
        in_correct = 0
        for raw_text, true_label in zip(X_test_raw, y_test):
            pred = eval_classifier.predict(raw_text)
            if not pred.is_fallback and pred.intent == true_label:
                in_correct += 1
        in_acc = in_correct / len(y_test) if y_test else 0.0

        oos_rejected = 0
        oos_accepted: List[str] = []
        for q in oos_queries:
            pred = eval_classifier.predict(q)
            if pred.is_fallback:
                oos_rejected += 1
            else:
                oos_accepted.append(f"{q} -> {pred.intent} ({pred.confidence:.2f})")
        oos_rate = oos_rejected / len(oos_queries) if oos_queries else 0.0

        # Prioritize OOS rejection >= 0.85 while maximizing in-scope accuracy
        meets_target = oos_rate >= 0.85
        score = (1.0 if meets_target else 0.0) + 0.65 * in_acc + 0.35 * oos_rate

        row = {
            "threshold": thresh,
            "in_scope_accuracy_with_fallback": round(in_acc, 4),
            "oos_rejection_rate": round(oos_rate, 4),
            "oos_rejected": oos_rejected,
            "oos_total": len(oos_queries),
            "oos_accepted_examples": oos_accepted,
        }
        sweep.append(row)

        if score > best_score:
            best_score = score
            best_thresh = thresh
            best_stats = row

    return best_thresh, {**best_stats, "sweep": sweep}


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    print("=" * 72)
    print("TRAINING & EVALUASI MODEL CHATBOT SAMSAT SUMBER KAB. CIREBON")
    print("Metode: Stemming Sastrawi + TF-IDF (Word / Hybrid Word+Char) + SVM")
    print("=" * 72)

    raw_df = load_samples(DATASET_PATH)
    preprocessor = IndonesianTextPreprocessor(slang_dict_path=SLANG_PATH)

    print(f"Total sampel mentah  : {len(raw_df)}")
    print(f"Total kelas intent   : {raw_df['intent'].nunique()}")

    print("\nMenjalankan preprocessing (dengan & tanpa Sastrawi)...")
    raw_df["text_stemmed"] = raw_df["text"].apply(
        lambda t: preprocessor.process(t, use_stemming=True).final_text
    )
    raw_df["text_unstemmed"] = raw_df["text"].apply(
        lambda t: preprocessor.process(t, use_stemming=False).final_text
    )

    # Deduplicate by (intent, text_stemmed) to prevent train/test leakage across equivalent slang variants
    df = (
        raw_df[raw_df["text_stemmed"].str.len() > 0]
        .drop_duplicates(subset=["intent", "text_stemmed"])
        .reset_index(drop=True)
    )
    removed_dups = len(raw_df) - len(df)
    print(f"Sampel unik (dedup)  : {len(df)} (dihapus duplikat: {removed_dups})")

    print("\nDistribusi data unik per intent:")
    print(df["intent"].value_counts().to_string())

    # Stratified 80/20 split using fixed random_state on deduplicated samples
    indices = np.arange(len(df))
    train_idx, test_idx = train_test_split(
        indices,
        test_size=0.2,
        random_state=42,
        stratify=df["intent"],
    )

    y_all = df["intent"].values
    y_train, y_test = y_all[train_idx], y_all[test_idx]
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    scenarios = [
        ("Tanpa Stemming + SVM Linear", df["text_unstemmed"].values, "linear", 1.5, False),
        ("Stemming Sastrawi + SVM Linear", df["text_stemmed"].values, "linear", 1.5, False),
        (
            "Stemming Sastrawi + Hybrid Word+Char + SVM Linear",
            df["text_stemmed"].values,
            "linear",
            1.5,
            True,
        ),
        ("Stemming Sastrawi + SVM RBF", df["text_stemmed"].values, "rbf", 2.0, False),
    ]

    comparison_results: List[Dict[str, Any]] = []
    reports_by_name: Dict[str, Dict[str, Any]] = {}
    preds_by_name: Dict[str, List[str]] = {}
    fitted_by_name: Dict[str, Any] = {}

    for name, texts, kernel, c_val, use_char in scenarios:
        X_train, X_test = texts[train_idx], texts[test_idx]
        pipe = IntentClassifier.build_pipeline(
            kernel=kernel, c_value=c_val, ngram_max=2, use_char_ngrams=use_char
        )
        pipe.fit(X_train, y_train)
        y_pred = pipe.predict(X_test)

        cv_scores = cross_val_score(
            IntentClassifier.build_pipeline(
                kernel=kernel, c_value=c_val, ngram_max=2, use_char_ngrams=use_char
            ),
            texts,
            y_all,
            cv=cv,
            scoring="accuracy",
        )

        acc = float(accuracy_score(y_test, y_pred))
        prec = float(precision_score(y_test, y_pred, average="macro", zero_division=0))
        rec = float(recall_score(y_test, y_pred, average="macro", zero_division=0))
        f1 = float(f1_score(y_test, y_pred, average="macro", zero_division=0))

        row = {
            "scenario": name,
            "kernel": kernel,
            "C": c_val,
            "use_char_ngrams": use_char,
            "test_accuracy": round(acc, 4),
            "test_precision_macro": round(prec, 4),
            "test_recall_macro": round(rec, 4),
            "test_f1_macro": round(f1, 4),
            "cv_accuracy_mean": round(float(cv_scores.mean()), 4),
            "cv_accuracy_std": round(float(cv_scores.std()), 4),
        }
        comparison_results.append(row)
        preds_by_name[name] = list(y_pred)
        fitted_by_name[name] = pipe

        full_rep = dict(row)
        full_rep["classification_report"] = classification_report(
            y_test, y_pred, output_dict=True, zero_division=0
        )
        full_rep["classification_report_text"] = classification_report(
            y_test, y_pred, zero_division=0
        )
        reports_by_name[name] = full_rep

    # Choose production winner between word-only Sastrawi Linear and hybrid Word+Char Sastrawi Linear
    candidate_names = [
        "Stemming Sastrawi + SVM Linear",
        "Stemming Sastrawi + Hybrid Word+Char + SVM Linear",
    ]
    winner_name = max(
        candidate_names,
        key=lambda n: (
            reports_by_name[n]["cv_accuracy_mean"],
            reports_by_name[n]["test_f1_macro"],
            reports_by_name[n]["test_accuracy"],
        ),
    )
    primary_report = reports_by_name[winner_name]
    primary_y_pred = preds_by_name[winner_name]

    print("\n" + "-" * 72)
    print("HASIL PERBANDINGAN SKENARIO:")
    for res in comparison_results:
        marker = " [DIPILIH]" if res["scenario"] == winner_name else ""
        print(
            f"- {res['scenario']:<50} | Acc: {res['test_accuracy']*100:5.2f}% | "
            f"F1: {res['test_f1_macro']*100:5.2f}% | "
            f"CV: {res['cv_accuracy_mean']*100:5.2f}% (±{res['cv_accuracy_std']*100:.2f}%){marker}"
        )

    print(f"\nClassification Report ({winner_name}):")
    print(primary_report["classification_report_text"])

    # Calibrate OOS fallback threshold on the held-out test split + OOS benchmark queries
    eval_classifier = IntentClassifier(
        dataset_path=DATASET_PATH,
        slang_dict_path=SLANG_PATH,
        confidence_threshold=0.35,
    )
    eval_classifier.pipeline = fitted_by_name[winner_name]
    test_texts_raw = df["text"].values[test_idx].tolist()
    best_threshold, oos_stats = calibrate_threshold(
        eval_classifier,
        test_texts_raw,
        list(y_test),
        OUT_OF_SCOPE_QUERIES,
    )

    print("\nKalibrasi Threshold Out-of-Scope (OOS):")
    for row in oos_stats["sweep"]:
        selected = " [DIPILIH]" if row["threshold"] == best_threshold else ""
        print(
            f"  thresh={row['threshold']:.2f} | In-Scope Acc: {row['in_scope_accuracy_with_fallback']*100:5.2f}% | "
            f"OOS Rejected: {row['oos_rejected']}/{row['oos_total']} ({row['oos_rejection_rate']*100:5.2f}%){selected}"
        )
    if oos_stats["oos_accepted_examples"]:
        print("  OOS yang lolos pada threshold terpilih:", oos_stats["oos_accepted_examples"])

    sorted_labels = sorted(df["intent"].unique().tolist())
    plot_confusion_matrix(
        list(y_test),
        primary_y_pred,
        sorted_labels,
        f"Confusion Matrix Klasifikasi Intent ({winner_name})",
        CM_PLOT_PATH,
    )
    plot_ablation_comparison(comparison_results, COMP_PLOT_PATH)

    # Train final production model on 100% of deduplicated dataset
    final_classifier = IntentClassifier(
        dataset_path=DATASET_PATH,
        slang_dict_path=SLANG_PATH,
        confidence_threshold=best_threshold,
    )
    final_classifier.pipeline = IntentClassifier.build_pipeline(
        kernel=primary_report["kernel"],
        c_value=primary_report["C"],
        ngram_max=2,
        use_char_ngrams=primary_report["use_char_ngrams"],
    )
    final_classifier.pipeline.fit(df["text_stemmed"].values, y_all)

    feature_label = (
        "TF-IDF Hybrid Word (1-2 gram) + Char_wb (3-5 gram)"
        if primary_report["use_char_ngrams"]
        else "TF-IDF Word (1-2 gram)"
    )
    report_payload = {
        "method": f"Stemming Sastrawi + {feature_label} + SVM ({primary_report['kernel'].title()}, C={primary_report['C']})",
        "selected_scenario": winner_name,
        "use_char_ngrams": primary_report["use_char_ngrams"],
        "confidence_threshold": best_threshold,
        "min_vocab_coverage": IntentClassifier.DEFAULT_MIN_VOCAB_COVERAGE,
        "data_hash": final_classifier.current_data_hash,
        "raw_samples": int(len(raw_df)),
        "unique_samples": int(len(df)),
        "duplicates_removed": int(removed_dups),
        "total_samples": int(len(df)),
        "train_samples": int(len(train_idx)),
        "test_samples": int(len(test_idx)),
        "total_intents": int(df["intent"].nunique()),
        "intent_distribution": df["intent"].value_counts().to_dict(),
        "test_accuracy": primary_report["test_accuracy"],
        "test_precision_macro": primary_report["test_precision_macro"],
        "test_recall_macro": primary_report["test_recall_macro"],
        "test_f1_macro": primary_report["test_f1_macro"],
        "cv_accuracy_mean": primary_report["cv_accuracy_mean"],
        "cv_accuracy_std": primary_report["cv_accuracy_std"],
        "oos_rejection_rate": oos_stats["oos_rejection_rate"],
        "oos_evaluation": oos_stats,
        "classification_report": primary_report["classification_report"],
        "ablation_comparison": comparison_results,
        "artifacts": {
            "model_path": str(MODEL_PATH.relative_to(BACKEND_DIR)),
            "confusion_matrix": str(CM_PLOT_PATH.relative_to(BACKEND_DIR)),
            "stemming_comparison": str(COMP_PLOT_PATH.relative_to(BACKEND_DIR)),
        },
    }

    final_classifier.save_model(MODEL_PATH, metadata=report_payload)
    with REPORT_PATH.open("w", encoding="utf-8") as f:
        json.dump(report_payload, f, indent=2, ensure_ascii=False)

    print(f"\nModel tersimpan di       : {MODEL_PATH}")
    print(f"Laporan evaluasi di      : {REPORT_PATH}")
    print(f"Confusion Matrix di      : {CM_PLOT_PATH}")
    print(f"Grafik perbandingan di   : {COMP_PLOT_PATH}")
    print("=" * 72)


if __name__ == "__main__":
    main()

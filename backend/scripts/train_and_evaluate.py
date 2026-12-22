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
from typing import Any, Dict, List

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
    output_path: Path,
) -> None:
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    plt.figure(figsize=(11, 8.5))
    sns.heatmap(
        cm,
        annot=True,
        fmt="d",
        cmap="Blues",
        xticklabels=labels,
        yticklabels=labels,
        cbar_kws={"label": "Jumlah Sampel"},
    )
    plt.title(
        "Confusion Matrix Klasifikasi Intent (Stemming Sastrawi + SVM)",
        fontsize=13,
        fontweight="bold",
        pad=14,
    )
    plt.xlabel("Prediksi Model", fontsize=11)
    plt.ylabel("Label Aktual", fontsize=11)
    plt.xticks(rotation=35, ha="right", fontsize=9)
    plt.yticks(rotation=0, fontsize=9)
    plt.tight_layout()
    plt.savefig(output_path, dpi=180)
    plt.close()


def plot_ablation_comparison(results: List[Dict[str, Any]], output_path: Path) -> None:
    df_res = pd.DataFrame(results)
    fig, ax = plt.subplots(figsize=(8.5, 5))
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
        "Perbandingan Konfigurasi Preprocessing Sastrawi & Kernel SVM",
        fontsize=12,
        fontweight="bold",
        pad=12,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(df_res["scenario"], rotation=15, ha="right", fontsize=9)
    ax.set_ylim(0, 112)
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


def main() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    print("=" * 70)
    print("TRAINING & EVALUASI MODEL CHATBOT SAMSAT SUMBER KAB. CIREBON")
    print("Metode: Stemming Sastrawi + TF-IDF + Support Vector Machine (SVM)")
    print("=" * 70)

    df = load_samples(DATASET_PATH)
    preprocessor = IndonesianTextPreprocessor(slang_dict_path=SLANG_PATH)

    print(f"Total sampel dataset : {len(df)}")
    print(f"Total kelas intent   : {df['intent'].nunique()}")
    print("\nDistribusi data per intent:")
    print(df["intent"].value_counts().to_string())

    print("\nMenjalankan preprocessing (dengan Sastrawi & tanpa Sastrawi untuk perbandingan)...")
    df["text_stemmed"] = df["text"].apply(lambda t: preprocessor.process(t, use_stemming=True).final_text)
    df["text_unstemmed"] = df["text"].apply(lambda t: preprocessor.process(t, use_stemming=False).final_text)

    # Split stratified 80% train, 20% test using fixed random_state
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
        ("Tanpa Stemming + SVM Linear", df["text_unstemmed"].values, "linear", 1.5),
        ("Stemming Sastrawi + SVM Linear", df["text_stemmed"].values, "linear", 1.5),
        ("Stemming Sastrawi + SVM RBF", df["text_stemmed"].values, "rbf", 2.0),
    ]

    comparison_results: List[Dict[str, Any]] = []
    primary_report: Dict[str, Any] = {}
    primary_y_pred: List[str] = []

    for name, texts, kernel, c_val in scenarios:
        X_train, X_test = texts[train_idx], texts[test_idx]
        pipe = IntentClassifier.build_pipeline(kernel=kernel, c_value=c_val, ngram_max=2)
        pipe.fit(X_train, y_train)
        y_pred = pipe.predict(X_test)

        cv_scores = cross_val_score(
            IntentClassifier.build_pipeline(kernel=kernel, c_value=c_val, ngram_max=2),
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
            "test_accuracy": round(acc, 4),
            "test_precision_macro": round(prec, 4),
            "test_recall_macro": round(rec, 4),
            "test_f1_macro": round(f1, 4),
            "cv_accuracy_mean": round(float(cv_scores.mean()), 4),
            "cv_accuracy_std": round(float(cv_scores.std()), 4),
        }
        comparison_results.append(row)

        if name == "Stemming Sastrawi + SVM Linear":
            primary_y_pred = list(y_pred)
            primary_report = dict(row)
            primary_report["classification_report"] = classification_report(
                y_test, y_pred, output_dict=True, zero_division=0
            )
            primary_report["classification_report_text"] = classification_report(
                y_test, y_pred, zero_division=0
            )

    print("\n" + "-" * 70)
    print("HASIL PERBANDINGAN SKENARIO:")
    for res in comparison_results:
        print(
            f"- {res['scenario']:<32} | Test Acc: {res['test_accuracy']*100:6.2f}% | "
            f"F1-Macro: {res['test_f1_macro']*100:6.2f}% | "
            f"5-Fold CV: {res['cv_accuracy_mean']*100:6.2f}% (±{res['cv_accuracy_std']*100:.2f}%)"
        )

    print("\nClassification Report (Stemming Sastrawi + SVM Linear):")
    print(primary_report["classification_report_text"])

    sorted_labels = sorted(df["intent"].unique().tolist())
    plot_confusion_matrix(list(y_test), primary_y_pred, sorted_labels, CM_PLOT_PATH)
    plot_ablation_comparison(comparison_results, COMP_PLOT_PATH)

    # Train final production model on 100% of dataset after evaluation
    final_classifier = IntentClassifier(
        dataset_path=DATASET_PATH,
        slang_dict_path=SLANG_PATH,
        confidence_threshold=0.25,
    )
    final_classifier.pipeline = IntentClassifier.build_pipeline(
        kernel="linear", c_value=1.5, ngram_max=2
    )
    final_classifier.pipeline.fit(df["text_stemmed"].values, y_all)

    report_payload = {
        "method": "Stemming Sastrawi + TF-IDF (1-2 gram) + SVM (Linear, C=1.5)",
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

    print(f"Model tersimpan di       : {MODEL_PATH}")
    print(f"Laporan evaluasi di      : {REPORT_PATH}")
    print(f"Confusion Matrix di      : {CM_PLOT_PATH}")
    print(f"Grafik perbandingan di   : {COMP_PLOT_PATH}")
    print("=" * 70)


if __name__ == "__main__":
    main()

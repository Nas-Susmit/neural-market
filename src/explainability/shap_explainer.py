# src/explainability/shap_explainer.py
import shap
import matplotlib.pyplot as plt
import numpy as np

def contributions(model, sequence, feature_names):
    flat = sequence.reshape(1, -1)
    values = shap.TreeExplainer(model.xgb).shap_values(flat, check_additivity=False).ravel()
    top = np.argsort(np.abs(values))[-10:][::-1]
    count = len(feature_names)
    return [
        {"feature": feature_names[index % count], "lag": int(sequence.shape[1] - 1 - index // count),
         "value": float(values[index])}
        for index in top
    ]


def explain_prediction(model, last_sequence, feature_names, unit="INR"):
    results = contributions(model, last_sequence, feature_names)[::-1]
    top_features = [f"{item['feature']} (lag {item['lag']})" for item in results]
    top_values = [item["value"] for item in results]

    fig, ax = plt.subplots(figsize=(10, 6), facecolor="white")
    colors = ["#18573f" if value >= 0 else "#9d302d" for value in top_values]
    ax.set_facecolor("white")
    ax.barh(top_features, top_values, color=colors)
    ax.set_xlabel(f"Contribution ({unit})")
    ax.set_title('Top 10 Feature Impacts')
    ax.axvline(x=0, color='gray', linestyle='--')
    plt.tight_layout()
    return fig
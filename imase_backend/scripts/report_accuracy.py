"""Print model accuracy as percentages in the terminal.

python scripts/report_accuracy.py
"""

from _common import bootstrap, dbs

from app.services import model_service


def pct(x) -> str:
    return f"{float(x) * 100:6.1f}%"


def main() -> None:
    bootstrap()
    with dbs.session_scope() as db:
        r = model_service.performance(db)
    print("\n=== TYRE MODELS (lap-time forecast) ===")
    print("Model              Status        MAE(s)  RMSE(s)  R2 (%)   Data")
    for t in r["tyre_models"]:
        if not t.get("trained"):
            print(f"{t['name']:<18} not trained")
            continue
        print(
            f"{t['name']:<18} {t['status']:<13} {t['mae_sec']:6.3f}  {t['rmse_sec']:7.3f}  {pct(t['r2_score'])}  {t.get('data_source')}"
        )
    print("(R2 = share of lap-time variation explained by the model)")
    for key, title in (
        ("safety_car", "SAFETY CAR (next-5-lap warning)"),
        ("vsc", "VIRTUAL SAFETY CAR"),
    ):
        s = r.get(key)
        if not s or not s.get("trained"):
            print(f"\n=== {title}: not trained ===")
            continue
        cm = s["confusion_matrix"]
        print(f"\n=== {title} | {s['name']} | data: {s.get('data_source')} ===")
        print(
            f"Accuracy  {pct(s['accuracy'])}   Precision {pct(s['precision'])}   Recall {pct(s['recall'])}"
        )
        print(
            f"F1-score  {pct(s['f1_score'])}   ROC-AUC   {pct(s['roc_auc'])}   (50% = coin flip)"
        )
        print(
            f"Confusion matrix: TP={cm['tp']} FP={cm['fp']} FN={cm['fn']} TN={cm['tn']}"
        )
        print(f"Event rate in test set: {pct(s.get('positive_rate', 0))}")
        for c in s.get("candidates", []):
            print(
                f"   candidate {c.get('name', c.get('key', '?')):<20} ROC-AUC {pct(c.get('roc_auc', 0))}"
            )
        if s.get("message"):
            print("Note:", s["message"])
    print(
        "\nNote: accuracy alone is misleading for rare events like Safety Cars; check Recall and ROC-AUC too."
    )


if __name__ == "__main__":
    main()

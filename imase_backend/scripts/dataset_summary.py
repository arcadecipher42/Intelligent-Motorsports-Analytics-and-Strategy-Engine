"""Print dataset statistics straight from the database (what the models are trained on).

  python scripts/dataset_summary.py              # real data (falls back to whatever is stored)
  python scripts/dataset_summary.py --source synthetic
"""
import argparse

from _common import bootstrap, dbs

from app.ml import datasets as ds
from app.processing import stats
from app.processing.source import effective_source


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", choices=["real", "synthetic"], default=None)
    a = ap.parse_args()
    bootstrap()
    with dbs.session_scope() as db:
        source = a.source or effective_source(db)
        df = stats.load_laps_df(db, source)
        if df.empty:
            print(f"No lap data stored for source '{source}'.")
            return
        sc = ds.build_sc_rows(df, for_training=True)
        drivers = df["driver_id"].nunique()
    races = df[["season_year", "round"]].drop_duplicates().shape[0]
    cols = ["lap_time_sec", "sector1_sec", "sector2_sec", "sector3_sec", "compound", "tyre_age", "track_status",
            "air_temp_c", "track_temp_c", "humidity_pct"]
    miss = df[cols].isna().mean() * 100
    print(f"Data source      : {source.upper()}")
    print(f"Seasons          : {df['season_year'].nunique()}  {sorted(df['season_year'].unique().tolist())}")
    print(f"Races            : {races}")
    print(f"Drivers          : {drivers}")
    print(f"Lap records      : {len(df)}")
    print(f"Missing % (all)  : {round(df.isna().mean().mean() * 100, 2)}   (mean over every column)")
    print(f"Missing % (key)  : {round(miss.mean(), 2)}   (mean over the columns below)")
    for c, v in miss.items():
        print(f"    {c:<14} {v:6.2f}%")
    if sc.empty:
        print("SC positive rate : n/a (no Safety Car training rows)")
    else:
        print(f"SC positive rate : {round(sc['y_sc'].mean() * 100, 2)}%  "
              f"({int(sc['y_sc'].sum())} positive of {len(sc)} lap rows; label = SC starts within the next "
              f"{ds.settings.safety_car_window_laps} laps)")
    if source == "synthetic":
        print("\nNOTE: this is SYNTHETIC demo data, not real F1 data.")


if __name__ == "__main__":
    main()
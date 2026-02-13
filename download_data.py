from pathlib import Path
import shutil

import kagglehub


src = Path(kagglehub.dataset_download("elemento/nyc-yellow-taxi-trip-data"))
dst = Path("data")
dst.mkdir(exist_ok=True)

for p in src.rglob("*.csv"):
    shutil.copy2(p, dst / p.name)

merged_path = dst / "yellow_tripdata_combined.csv"
csv_files = sorted(p for p in dst.glob("*.csv") if p.name != merged_path.name)

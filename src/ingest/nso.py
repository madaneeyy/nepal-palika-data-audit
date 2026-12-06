"""Day 5 - download official 2021 census figures from Nepal's National Statistics Office (NSO).

Source: National Population and Housing Census 2021 results site, censusresults.nsonepal.gov.np
  - Indv01_PopulationBySex.csv: population, households, male, female for the nation, provinces,
    districts and all 753 local levels (+ one 'INSTITUTIONAL' row per district for people
    counted in institutions; local levels + institutional rows sum to the national total)
  - /files/ward/P<1-7>/Indv_SexRatioChildAndTotal_Ward.xlsx: one row per ward (6,743 wards);
    used only to count wards per local level

Other NSO hosts (data.nsonepal.gov.np, nsonepal.gov.np) did not respond from outside Nepal
when this was written; this host did.

Outputs (data/raw/nso/): the files above + manifest.json (URL, retrieval time, SHA-256).

Run:  python -m src.ingest.nso
"""

import hashlib
from datetime import UTC, datetime

from src.common import config as C
from src.common.http import PoliteSession
from src.common.io import write_json

BASE = "https://censusresults.nsonepal.gov.np"
FILES = {
    "Indv01_PopulationBySex.csv": "/files/longform-dataset/Indv01_PopulationBySex.csv",
    **{f"ward_P{p}.xlsx": f"/files/ward/P{p}/Indv_SexRatioChildAndTotal_Ward.xlsx" for p in range(1, 8)},
}


def main() -> None:
    C.RAW_NSO.mkdir(parents=True, exist_ok=True)
    session = PoliteSession(min_interval=1.0, timeout=180)
    manifest = []
    for name, path in FILES.items():
        data = session.get(BASE + path).content
        (C.RAW_NSO / name).write_bytes(data)
        manifest.append({"file": name, "url": BASE + path, "bytes": len(data),
                         "sha256": hashlib.sha256(data).hexdigest(),
                         "retrieved": datetime.now(UTC).isoformat(timespec="seconds")})
        print(f"  {name}: {len(data) / 1e3:.0f} kB")
    write_json(C.RAW_NSO / "manifest.json", manifest)


if __name__ == "__main__":
    main()

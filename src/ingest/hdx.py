"""Day 5 - download the official administrative register: Nepal COD-AB on HDX.

"Nepal - Subnational Administrative Boundaries" (cod-ab-npl), source: Survey Department of
Nepal, published by UN OCHA on the Humanitarian Data Exchange under CC BY-IGO.

Admin level 3 has 775 units = the 753 local levels + 22 protected areas (national parks,
reserves, Lumbini development area) mapped as their own units. The 7th character of the
pcode gives the unit type (checked against the official totals 6 / 11 / 276 / 460):
  1 metropolitan city, 2 sub-metropolitan city, 3 municipality, 4 rural municipality,
  5 protected area (not a local level)

Outputs (data/raw/hdx/):
  package.json            HDX metadata (version, review dates, licence) for provenance
  npl_admin_boundaries.xlsx
  npl_admin3.geojson      level-3 polygons (extracted from the GeoJSON zip)

Run:  python -m src.ingest.hdx
"""

import io
import zipfile

from src.common import config as C
from src.common.http import PoliteSession
from src.common.io import write_json

PACKAGE_API = "https://data.humdata.org/api/3/action/package_show"
PACKAGE_ID = "cod-ab-npl"
WANTED = {"npl_admin_boundaries.xlsx": None, "npl_admin_boundaries.geojson.zip": "npl_admin3.geojson"}


def main() -> None:
    C.RAW_HDX.mkdir(parents=True, exist_ok=True)
    session = PoliteSession(min_interval=1.0, timeout=600)
    package = session.get(PACKAGE_API, params={"id": PACKAGE_ID}).json()["result"]
    write_json(C.RAW_HDX / "package.json", package)
    print(f"  {package['title']} | modified {package.get('last_modified')} | {package.get('license_title')}")

    urls = {r["name"]: r["url"] for r in package["resources"]}
    for name, member in WANTED.items():
        data = session.get(urls[name]).content
        if member is None:
            (C.RAW_HDX / name).write_bytes(data)
            print(f"  saved {name} ({len(data) / 1e6:.1f} MB)")
        else:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                (C.RAW_HDX / member).write_bytes(z.read(member))
            print(f"  extracted {member} from {name}")


if __name__ == "__main__":
    main()

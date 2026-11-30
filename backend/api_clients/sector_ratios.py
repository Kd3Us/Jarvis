"""Sector ratios (DGE). Run from backend/: python -m api_clients.sector_ratios"""

from pathlib import Path

from api_clients.base import ApiClient, ApiError

SECTOR_CODE = "6202A"
LOCAL_COPY_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "benchmark" / f"ratios_secteur_{SECTOR_CODE}.csv"
)


class SectorRatiosClient(ApiClient):
    base_url = "https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/ratios_inpi_bce_sectors"

    @classmethod
    def fetch_columns(cls) -> list[str]:
        dataset = cls.parse_json(cls.get())
        return [field["name"] for field in dataset["fields"]]

    @classmethod
    def fetch_years(cls) -> list[str]:
        query = {"select": "exercice", "group_by": "exercice", "order_by": "exercice", "limit": 100}
        answer = cls.parse_json(cls.get("records", query))
        return [record["exercice"] for record in answer["results"]]

    @classmethod
    def save_local_copy(cls, sector_code: str, output_path: Path) -> None:
        query = {"where": f'classe_naf="{sector_code}"', "order_by": "classe_ca,exercice", "delimiter": ","}
        csv_text = cls.get("exports/csv", query).content.decode("utf-8-sig")
        csv_lines = csv_text.splitlines()
        if len(csv_lines) < 2 or not csv_lines[0].startswith("classe_naf,"):
            raise ApiError(f"no usable data for sector {sector_code}")
        cls.save_file(("\n".join(csv_lines) + "\n").encode("utf-8"), output_path)


if __name__ == "__main__":
    column_names = SectorRatiosClient.fetch_columns()
    print(f"{len(column_names)} columns: {', '.join(column_names)}")
    print(f"Years: {', '.join(SectorRatiosClient.fetch_years())}")
    SectorRatiosClient.save_local_copy(SECTOR_CODE, LOCAL_COPY_PATH)
    print(f"Local copy: {LOCAL_COPY_PATH}")

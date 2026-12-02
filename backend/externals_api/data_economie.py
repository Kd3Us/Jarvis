import os

from dotenv import load_dotenv

from backend.externals_api.base_api import BaseApi


class EconomieGouvAPI(BaseApi):

    load_dotenv()

    base_url = os.environ["DATA_ECONOMIE_API"]
    dataset_id = ""                     

    def search(self, where=None, limit=100, offset=0):
        params = {"limit": limit, "offset": offset}
        if where:
            params["where"] = where
        return self.get(f"/catalog/datasets/{self.dataset_id}/records", **params)


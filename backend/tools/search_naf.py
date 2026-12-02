import os

from dotenv import load_dotenv

from backend.externals_api.base_api import BaseApi


class NafApi(BaseApi):
    load_dotenv()
    base_url = os.environ["SEARCH_NAF"]

    def run(self, code_naf:list, page=1):
        return [self.get("/search", activite_principale=naf, page=page, per_page=25) for naf in code_naf]

    def get_siren_dict(self, code_naf: list, page=1):
        reponses = self.run(code_naf, page)
        return {
            naf: [entreprise["siren"] for entreprise in data["results"]]
            for naf, data in zip(code_naf, reponses)
        }


if __name__ == "__main__":
    data = NafApi()
    print(data.get_siren_dict(["46.38B"]))
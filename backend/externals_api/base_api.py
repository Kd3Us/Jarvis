from abc import ABC

import requests


class BaseApi(ABC):

    base_url = ""

    def __init__(self, timeout = 30):
        self.timeout = timeout
        self.session = requests.Session()

    def get(self, endpoint = "", **params):
        reponse = self.session.get(self.base_url + endpoint, params = params, timeout = self.timeout)
        reponse.raise_for_status()
        return reponse.json()

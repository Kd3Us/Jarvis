from backend.externals_api.data_economie import EconomieGouvAPI


class RatiosEntrepriseAPI(EconomieGouvAPI):
    dataset_id = "ratios_inpi_bce"

    def run(self, sirens):
        liste = ", ".join(f'"{s}"' for s in sirens)
        return self.search(where=f"siren IN ({liste})", limit=100)


class RatiosSecteurAPI(EconomieGouvAPI):
    dataset_id = "ratios_inpi_bce_sectors"

    def run(self, secteur):
        return self.search(where=f'classe_naf LIKE "{secteur}%"', limit=100)


if __name__ == "__main__":
    list_siren = ['487663502', '380824888']
    ratio_entreprise_object = RatiosEntrepriseAPI()
    print(ratio_entreprise_object.run(list_siren))
    print ("_"*50)
    secteur = "4638"
    ratio_secteur_object = RatiosSecteurAPI()
    print(ratio_secteur_object.run(secteur))
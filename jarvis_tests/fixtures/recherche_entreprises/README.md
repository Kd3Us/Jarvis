# Recorded answers of the API Recherche d'entreprises (BEN-01)

Real answers of `GET https://recherche-entreprises.api.gouv.fr/search`, recorded on 2026-12-27,
**cleaned before being written**: no names, no addresses, no managers.

| File | Query | What it shows |
|---|---|---|
| `la_poste_siren.json` | `q=356000000&minimal=true&include=siege&per_page=1` | A real company by SIREN (La Poste, the example of the official documentation): NAF `53.10Z`, legal category `5510`, headcount band `53`, region `11` |
| `la_poste_siret.json` | `q=35600000000048&minimal=true&include=siege,matching_etablissements&per_page=1&limite_matching_etablissements=1` | The same company by the SIRET of its head office: the region of the matching establishment |
| `siren_non_attribue.json` | `q=123456782&minimal=true&include=siege&per_page=1` | A number that passes the Luhn key: the API still answers `total_results: 1`, every business field `null` (no NAF code): « introuvable ou non diffusible » |

Rules (checked by `test_company_fixtures_privacy.py`):

- `minimal=true` without `dirigeants` in `include`: the API does not send the managers.
- Removed from the recorded answers: every name (`nom_complet`, `nom_raison_sociale`, `sigle`,
  `nom_commercial`, `liste_enseignes`) and every address or location finer than the region
  (`adresse`, street fields, `code_postal`, `commune`, `departement`, `epci`, coordinates).
- The real SIREN of La Poste is allowed here only (exception to the « no real SIREN in fixtures »
  rule of `docs/schemas/balance_sheet.md`, approved for BEN-01). Never in a balance sheet fixture.
- A 429 answer was not recorded (it would mean flooding the service): the tests build it.

# Recorded answers of data.economie.gouv.fr — sector ratios INPI-BCE (BEN-03)

Real answers of the Opendatasoft API v2.1 of data.economie.gouv.fr, recorded on 2026-12-27,
**written as received** (no cleaning needed: sector aggregates, no company name, no SIREN, no address).

- **Source**: dataset `ratios_inpi_bce_sectors`, « indicateurs sectoriels financiers (BCE/INPI) »,
  published by the DGE on data.economie.gouv.fr.
- **Licence**: Licence Ouverte v2.0 (Etalab),
  https://www.etalab.gouv.fr/wp-content/uploads/2017/04/ETALAB-Licence-Ouverte-v2.0.pdf
  (reuse allowed if the source and the date of its last update are cited).
- **Dates of the dataset** (both kept, neither chosen over the other):
  - `modified` = **2023-02-27** (date of modification declared by the producer);
  - `data_processed` = **2025-02-03** (last processing of the data by the portal).

Base address: `https://data.economie.gouv.fr/api/explore/v2.1/catalog/datasets/ratios_inpi_bce_sectors`.
`<12 fields>` = `part_ca_marge_brute`, `part_ca_resultat_net`, `credit_clients_jours`,
`credit_fournisseurs_jours`, each in `_q25`, `_q50`, `_q75` (the fields read by the code).

| File | Query | What it shows |
|---|---|---|
| `dataset_metadata.json` | `GET <base>` | Fields (100: 20 indicators in q10…q90, `classe_naf`, `classe_ca`, `exercice` text, `cohorte` int), licence, both dates, 22 159 records. No `data_year` nor `retrieved_at` field: the local copy adds them |
| `records_4669.json` | `GET <base>/records?select=exercice,classe_ca,cohorte,<12 fields>&where=classe_naf="4669"&order_by=exercice desc&limit=100` | Class of the demo: 35 rows, 2014 to 2022; 2022 has only `*` (220) and `<2M` (172) against 5 374 and 3 382 in 2021 |
| `records_4639.json` | same with `classe_naf="4639"` | 25 rows, 2015 to 2021, no 2022 row |
| `records_by_exercice.json` | `GET <base>/records?select=exercice,count(*) as n,sum(cohorte) as entreprises&group_by=exercice&order_by=exercice&limit=100` | Rows and companies per exercice: 2022 has 658 rows and 255 106 companies against 3 463 and 5 322 605 in 2021 |

Rules:

- No test reaches the network (`conftest.py` blocks `urlopen`): these files are the only source answers
  of `test_sector_freshness.py`.
- To record them again, run the same queries and update this README (date of recording, both dates of
  the dataset). The local copy `data/sector/ratios_inpi_bce_sectors.json` is checked against
  `records_4669.json` and `records_4639.json`: refresh both together.

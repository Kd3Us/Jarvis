# Local copy of the INPI-BCE sector ratios (BEN-03, D32)

`ratios_inpi_bce_sectors.json` is a copy of **real data**, written only by
`backend/refresh_sector_ratios.py` from the source, never by hand. The Benchmark agent reads it only
when the source does not answer; its answer then says « copie locale du JJ/MM/AAAA ».

## Source and licence

- **Source**: dataset `ratios_inpi_bce_sectors`, « indicateurs sectoriels financiers (BCE/INPI) »,
  published by the DGE on data.economie.gouv.fr
  (https://data.economie.gouv.fr/explore/dataset/ratios_inpi_bce_sectors/).
- **Licence**: Licence Ouverte v2.0 (Etalab),
  https://www.etalab.gouv.fr/wp-content/uploads/2017/04/ETALAB-Licence-Ouverte-v2.0.pdf.
  Reuse requires citing the source and the date of its last update: both dates of the dataset are
  kept below and in the header of the file.
- **Dates of the dataset**, as read on 2026-12-27:
  - `dataset_modified` = **2023-02-27** (date of modification declared by the producer);
  - `data_processed` = **2025-02-03** (last processing of the data by the portal).
- **Copy read on**: `retrieved_at` = **2026-12-27**.

## Content

- Classes NAF **4669** (former demo company, MVP-21) and **4639** (demo company since DAT-11, D34):
  35 and 25 rows, exercices 2014 to 2022.
- Header: `dataset`, `provider`, `license`, `license_url`, `dataset_modified`, `data_processed`,
  `retrieved_at`, `classes`.
- Each row: `exercice`, `classe_ca`, `cohorte`, the 12 fields read by the code
  (`part_ca_marge_brute`, `part_ca_resultat_net`, `credit_clients_jours`, `credit_fournisseurs_jours`
  in `_q25`, `_q50`, `_q75`), as received, plus three added fields: `classe_naf`, `data_year`
  (= `exercice`) and `retrieved_at`.
- The 2022 exercice of the source is very incomplete (about 5 % of the companies of 2021): the tool
  sets aside an exercice whose cohort is under half of the largest cohort of its band (D32).

## Labels of the activities (BEN-02, D56)

`naf_rev2.json` holds the labels of the four levels of the NAF rév. 2 used here: 88 divisions, 272 groups, 615 classes and
732 sub-classes.

- **Origin**: INSEE, <https://www.insee.fr/fr/information/2120875>, read through the npm package `@socialgouv/codes-naf`
  1.1.1 (Apache-2.0), which copies it, on **2026-12-28**. Four double spaces and one non-breaking space (43.99) became
  one space, nothing else was changed. The package is not a dependency: only this file is used.
- **Licence**: Licence Ouverte 2.0 (Etalab), [terms of the INSEE](https://www.insee.fr/fr/information/2008466).
- **Compared with the INSEE itself**: the 732 labels of the sub-classes are those of its
  [table between the two versions of the NAF](https://www.insee.fr/fr/information/8617910), read on 2026-12-28. The labels of the
  divisions, groups and classes were not compared: that table does not have them.
- **Until when**: the NAF 2025 replaces the NAF rév. 2 in January 2027
  ([INSEE](https://www.insee.fr/fr/information/2406147)). The sector ratios stay in NAF rév. 2, so these labels stay the right
  ones for the comparison. The conversion of a new code is the subject of BEN-06.
- Made again with: `npm pack @socialgouv/codes-naf@1.1.1`, then `package/index.json`, one line per code.

## Refresh

From the root of the repository (network needed, standard library only):

    python backend/refresh_sector_ratios.py

Nothing is written when the source fails or a class comes back empty: the previous copy stays.
After a refresh, update the dates above and the recorded answers of
`jarvis_tests/fixtures/ratios_inpi_bce/` (the tests compare the copy with them).

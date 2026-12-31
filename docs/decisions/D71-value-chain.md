# D71. Competitors, possible customers, partners: a table of activities written by hand, on the roadmap, and no names

Report of a spike, kept with the decisions ([DECISIONS.md](../DECISIONS.md)). Ticket BEN-05, tried on 2026-12-29, no code kept.
**Proposed by the spike, to validate by the project lead.** The public figures were read that day.

- **Question** (asked by the teacher): does the comparison cover possible customers and partners, or only competitors?
- **Today**: it compares two margins with the companies of the same class and of the same size ([D33](../DECISIONS.md)), and names close
  activities ([D56](D56-close-activities.md)). It says nothing about who buys and who supplies.
- **Recommendation**: **no-go before the defense, go for the roadmap if a director finds the table useful**, one sector at a time, with
  activities, counts and dated figures. Not now: two days of code before a freeze on 5 January (date to validate), for a table that nobody
  who knows the trade has read. **No list of companies** (see « Limits »).

## Method

1. Start from the activity of the company in the NAF, the official list of activities: `46.39B`, « Commerce de gros (commerce
   interentreprises) alimentaire non spécialisé », typed by hand for the demo.
2. Give each activity around it a label, with one question for each:
   - **competitor**: does it sell the same goods to the same customers?
   - **possible customer**: does it buy what the company sells?
   - **partner**, that is a supplier or a service provider: does it sell to the company, or work for it?

   An activity can have several labels: a buying centre (« centrale d'achat ») buys from wholesalers and sells to them.
3. Write the reason in one line, and what it rests on: a public source, or our own reading of the label, said as such.
4. Add what the public sources say about this activity: two years of ratios, because one year can mislead, the change in sales this year,
   and how many companies there are in the department.

**What the reasons rest on.** One survey of the Insee says who food wholesalers buy from and sell to in France
([Insee Focus 58](https://www.insee.fr/fr/statistiques/2121623), 2016, figures of 2013). For the non-specialised ones, in % of what they
sell or buy in France:

| Customers | % of sales | Suppliers | % of purchases |
|---|---|---|---|
| Retailers | 50.3 | Producers | 86.6 |
| Buying centres | 24.0 | Buying centres and wholesalers | 11.9 |
| Private persons and institutions (« collectivités ») | 7.6 | Others | 1.5 |
| Other wholesalers | 6.7 | | |
| Producers | 4.8 | | |
| Others | 6.6 | | |

## The table for the demo sector

| Label | Activity (NAF) | Reason, and what it rests on | Net margin, 2019 then 2021 | Supplier debts in days of purchases, 2019 then 2021 | Sales, 2026 against 2025 | Companies in the Rhône |
|---|---|---|---|---|---|---|
| Competitor, also customer and supplier | 46.39 Non-specialised food wholesalers | Same goods (NAF); same customers is our reading. Wholesalers also buy 6.7 % of the sales and sell a part of the 11.9 % (Insee) | 1.42, 2.61 % | 47, 51 | + 0.3 % (all of 46.3) | 37 |
| Competitor, for a part | 46.31, 46.32, 46.33, 46.34, 46.38 Specialised food wholesalers: fruit, meat, dairy, drinks, others | Same group 46.3, a part of the same goods (NAF) | 0.58 to 1.98 %, 1.07 to 3.85 % | 37 to 72, 38 to 76 | + 0.3 % (all of 46.3) | not counted |
| Possible customer | 47.11 Food shops, from the corner shop to the hypermarket | Retailers are the first customers (Insee) | 1.24, 1.65 % | 29, 27 | + 3.7 % | 282 |
| Possible customer | 56.10 Restaurants | They buy food to cook it (our reading) | 2.99, 9.54 % | 39, 45 | + 3.4 % | 422 |
| Possible customer | 56.21 Caterers | Same (our reading) | 2.05, 7.33 % | 42, 48 | not read | not counted |
| Possible customer | 56.29 Contract catering: schools, companies | Same (our reading) | 1.76, 1.88 % | 56, 64 | not read | 19 |
| Possible customer | 55.10 Hotels | Breakfast, restaurant (our reading) | 3.78, 1.71 % | 59, 80 | + 4.5 % | 245 |
| Possible customer | 87.10 Nursing homes | Meals of the residents (our reading). Institutions buy a part of the 7.6 % above (Insee) | 6.56, 7.12 % | 65, 64 | not read | 68 |
| Possible customer and partner | 46.17 Buying centres and agents | A quarter of the sales, a part of the purchases (Insee) | 2.98, 2.18 % | 46, 53 | not read | not counted |
| Partner | 10.39, 10.51, 10.82, 10.85, 10.89, 11.07 Food and drink manufacturers, six classes that we chose | Producers are the first suppliers (Insee) | 1.32 to 4.49 %, 1.52 to 6.00 % | 51 to 59, 50 to 71 | not read | not counted |
| Partner | 52.10 Warehouses | They keep the goods (our reading) | 3.36, 4.08 % | 69, 67 | not read | 14 (cold stores) |
| Partner | 49.41 Road freight | They carry them (our reading) | 1.84, 1.72 % | 40, 44 | not read | not counted |

- **Margin and debts**: medians (half of the companies are under, half above) of the whole class, in all of France, from the source that the
  Benchmark already uses ([ratios_inpi_bce_sectors](https://data.economie.gouv.fr/explore/dataset/ratios_inpi_bce_sectors), Licence Ouverte
  v2.0, changed by its producer on 2023-02-27, processed by the portal on 2025-02-03). To read them again:
  `classe_naf in ("4711", …) and exercice in ("2019", "2021") and classe_ca = "*"`. It describes none of its fields: the formulas are
  deduced ([D33](../DECISIONS.md)), and we read « * » as all sizes together ([D32](../DECISIONS.md)). The Benchmark takes the companies of the
  same size: for 46.39 it shows 3.13 %, not 2.61 %.
- **Sales**: the first ten months of 2026 compared with the same months of 2025, in the monthly turnover index of the Insee for
  [46.3](https://www.insee.fr/fr/statistiques/serie/010770757), [47.11](https://www.insee.fr/fr/statistiques/serie/010770613),
  [56.1](https://www.insee.fr/fr/statistiques/serie/010774679) and [55.1](https://www.insee.fr/fr/statistiques/serie/010775055). In euros:
  rising prices are in it. Published on 18 December 2026. October is provisional.
- **Companies**: active, ten employees or more, with at least one establishment in the Rhône, from the public directory that Echo already
  asks for a SIREN: `recherche-entreprises.api.gouv.fr/search?activite_principale=56.10A&departement=69&etat_administratif=A`, with the
  headcount codes 11 to 53. Counted for 46.39B, 47.11B, C, D and F, 56.10A, 56.29A, 55.10Z, 87.10A and 52.10A. They are not the companies of
  the margins, which are of all sizes and all regions.

**What the screen could say**, written by the code: « Clients possibles : les magasins d'alimentation. 282 entreprises de dix salariés ou plus
ont au moins un établissement dans le Rhône (annuaire public, 29 décembre 2026). Dans toute la France, les ventes de ce secteur sur les dix
premiers mois de 2026 dépassent de 3,7 % celles des mêmes mois de 2025, hausse des prix comprise (Insee). C'est une activité, pas une liste
de clients. »

## What it teaches

- **The demo shows the need**: one customer makes 38 % of the sales ([fictitious data](../../data/internal/README.md)). The table says where
  to look for others.
- **One year alone misleads, and 2021 is an unusual one.** The net margin of the restaurants goes from 2.99 % to 9.54 %, and in 2021 a quarter of
  the hotels lost 18.71 % of their sales or more, against 3.46 % in 2019. The sales of 2021 were 36 % under those of 2019 for the hotels, and
  20 % for the restaurants (same index of the Insee): closures and public aid are a likely cause (our reading). **This concerns the Benchmark
  too**: in the class and size of the demo, the median net margin was between 1.21 and 1.54 % from 2017 to 2020, and 3.13 % in 2021
  ([local copy](../../data/sector/ratios_inpi_bce_sectors.json)). Since BEN-07 ([D73](D73-sector-cautions.md)), the reserve of the comparison says it.
- **The sales of a market have a recent and official source**: the monthly index of the Insee, up to October 2026. Prices included, the sales
  of the three customer sectors that we read grow by 3.4 to 4.5 %, those of the food wholesalers by 0.3 %. Inside the food shops, the general
  food shops ([47.11B](https://www.insee.fr/fr/statistiques/serie/010770422)), often small, grow by 10.8 %. It is one part of the health of a
  market: it says nothing of the margins.
- **The supplier debts may be useful (to validate), but they do not say who pays late.** Among the possible customers, in both years, the food
  shops owe the least, and contract catering, the hotels and the nursing homes the most. It is a balance at the end of the year, for all the
  suppliers, without the agreed terms. The sectors are compared with each other, never with the 80.5 days of sales that our director's own
  customers owe him: the formulas differ ([D33](../DECISIONS.md)). For a partner, the useful figure is what its own customers owe it: 22 to 45
  days of sales for the manufacturers, 52 for the warehouses, 54 for road freight (2021).

## Limits

- **An activity is not a customer, and the same code does not make a competitor** ([D56](D56-close-activities.md)). The table says who could
  buy, not who will buy from this company, nor in which area.
- **D56 refused a table written by hand** (« one sector only, and nothing to justify it »), and this one keeps the weakness: one sector, and
  seven of its twelve lines rest on our own reading of a label. We propose it because the NAF says what a company does, not to whom it sells.
  Someone who knows the trade has to read it first (to validate).
- **Names are within reach, and we do not propose them.** One request gives the number of restaurant companies, 422, and 25 names. On the
  first pages of the seven requests, 95 companies out of 158 had refused that their data be used for commercial prospecting, 47 had not, and
  16 have no answer (field `opposition_diffusion_commerciale`, which the [documentation](https://recherche-entreprises.api.gouv.fr/docs/)
  ties to the GDPR, the European law on personal data). A first page is not a sample. A full answer also holds the names of the directors. A
  list without these names, and without the companies that refused, is possible. We leave it out all the same: no legal advice was taken.
- **The survey is old and wide**: figures of 2013, no line for the restaurants or the hotels, and the page does not say where they are counted.
  9.5 % of the food wholesalers make 90 % of the turnover (same page): it describes mostly the largest ones, not a company of 20 employees. Its
  groups are not NAF codes: the links with 47.11, with the manufacturers and with the nursing homes are ours. Large shops often buy through
  their own buying centre (our reading): the 282 food shops are not 282 possible customers for our director.
- **One row can hide several trades**: 46.39 also holds the wholesalers of frozen food, 56.10 the fast food, 87.10 the homes for disabled
  people. Bars (56.30) and the other food shops (47.29) were read and left out. Other partners are missing: a bank, a company that advances
  the money of the invoices, a wholesaler to buy with.
- **The codes change in January 2027** (NAF 2025), before the defense. The ratios keep the old classes, and [D63](D63-naf-2025.md) converts.
  Some counts cannot be read again: 46.39B is merged with the frozen food (`46.39Y`), 56.29A with the other catering (`56.22Y`).
- **No director has read this table**: that he would use it is **to validate**.

## What it would take

| Step | What | Work (to validate) |
|---|---|---|
| 1 | The table of the demo sector in `data/sector/`, with its reasons and dates; a section under the comparison; the ratios read by the code, one request for all the classes; sentences and limits written by the code; tests | about two days |
| 2 | The monthly index of the Insee, for these sectors and for the Benchmark | not estimated: a new source, its format and its failures |
| 3 | Another sector | one table by hand for each, by someone who knows the trade |

- **Alternatives rejected**:
  - a model that writes the table: it can invent a link, and gives another answer from one day to the next;
  - the input-output tables of the national accounts: they follow the products and count trade as a margin
    ([definition](https://www.insee.fr/fr/metadonnees/definition/c1417)), so they do not say what goes through a wholesaler. They could give
    an official reason for a company that makes something (to look at for step 3);
  - a list of names (above).

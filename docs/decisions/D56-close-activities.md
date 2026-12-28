# D56. Two activities are close by their place in the NAF, then by the words of their labels

Same format as [DECISIONS.md](../DECISIONS.md). Ticket BEN-02. Completes D31 (code of the company) and D33 (comparison).

- **Context**: Echo only knew the exact code of the company. A typing mistake was not seen, nothing said which activities
  look like this one, and when the sector data has no row for the code the user was left without a next step.
- **Choice**, in [naf_neighbours.py](../../backend/services/naf_neighbours.py):
  1. **the tree of the NAF rév. 2**: same class (46.39), then same group (46.3), then same division (46);
  2. inside a level, **the words shared by the labels**, more words first, then the order of the codes;
  3. a word counts from four letters; one used by more than 20 of the 732 labels (« commerce », « fabrication »,
     « spécialisé ») does not, nor the few rarer ones that name no activity (« à base de », « technique »,
     `_EMPTY_WORDS`): with them, the first neighbour of a butcher would be the tobacconist;
  4. a division is wide (46 is all the wholesale trade): an activity of the same division is close only if it shares a
     word. When nothing is close, the one word that names the division is tried: a bar (56.30Z) is in « Restauration »;
  5. **each one has its reason in one line**: « Même groupe 46.3 : … Mot commun : alimentaire. »
- **What it changes for the user**: under « Code NAF », the name of the activity and up to five close ones. When the class
  is absent from the ratios of the INPI, « Limites » proposes up to three codes of other classes to try, with their labels.
  An activity of the same class changes nothing to the comparison: the class is compared as a whole, and the screen says so.
- **Echo never compares with another activity by itself**: a median of a neighbour, shown as the one of the sector, would be
  a wrong figure. The user types the other code, and « Limites » says that it was typed.
- **Tests (written first)**: `test_naf_neighbours.py`: food wholesale (the demo), electricians, restaurants, software,
  vets and accountants (nothing close), then a check of the 732 codes; `tests/components/naf-activity.test.tsx`. The
  existing test of the sentence of `sector_class_missing` compares the longer sentence.
- **Limit**:
  - close in the NAF does not mean competitor, customer or partner: it is the subject of BEN-05;
  - the labels say little: « Supérettes » shares no word with « Supermarchés », and only the tree brings them closer;
  - a group can gather unrelated trades: a hairdresser (96.02A) gets the undertakers (96.03Z), both « Autres services
    personnels ». Two divisions are never compared: a bakery (10.71C) does not get the bread shops (47.24Z);
  - 20 labels, five activities and three codes were set by looking at 17 activities: **to validate** by the team;
  - whether the sector data has the proposed codes is not known before trying them;
  - from January 2027 the official codes are those of the NAF 2025: a code copied from a new document can be missing here.
- **Alternatives rejected**: a model or embeddings to compare the labels (no reason to show, and another answer from one day
  to the next); a table of close activities written by hand (one sector only, and nothing to justify it).

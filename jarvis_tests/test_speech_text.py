"""VOI-03: what the voice says (backend/voice/speech_text.py, spoken_figures.py and french_numbers.py).

A chat answer is Markdown with symbols and figures. The speech model gets plain French sentences: no symbol
is left to be pronounced, amounts and percentages are written as they are said.
"""

from __future__ import annotations

import string

import pytest
from voice.french_numbers import integer_words, ordinal_words
from voice.speech_text import (
    MAX_SENTENCE_CHARS,
    MAX_SPOKEN_CHARS,
    REST_ON_SCREEN,
    spoken_sentences,
)


def said(text: str) -> str:
    return " ".join(spoken_sentences(text))


# --- numbers ----------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("number", "words"), [
    (0, "zéro"), (1, "un"), (16, "seize"), (17, "dix-sept"), (20, "vingt"), (21, "vingt et un"),
    (22, "vingt-deux"), (70, "soixante-dix"), (71, "soixante et onze"), (77, "soixante-dix-sept"),
    (80, "quatre-vingts"), (81, "quatre-vingt-un"), (90, "quatre-vingt-dix"), (91, "quatre-vingt-onze"),
    (99, "quatre-vingt-dix-neuf"), (100, "cent"), (101, "cent un"), (200, "deux cents"), (280, "deux cent quatre-vingts"),
    (999, "neuf cent quatre-vingt-dix-neuf"), (1000, "mille"), (1001, "mille un"), (2025, "deux mille vingt-cinq"),
    (80_000, "quatre-vingt mille"), (200_000, "deux cent mille"), (1_000_000, "un million"),
    (7_200_000, "sept millions deux cent mille"), (1_945_800, "un million neuf cent quarante-cinq mille huit cents"),
    (2_000_000_000, "deux milliards"), (3_000_000_001, "trois milliards un"),
])
def test_whole_numbers_in_words(number, words):
    assert integer_words(number) == words


@pytest.mark.unit
@pytest.mark.parametrize(("number", "words"), [(1, "premier"), (2, "deuxième"), (4, "quatrième"), (5, "cinquième"),
                                               (9, "neuvième"), (21, "vingt et unième"), (30, "trentième")])
def test_ranks_in_words(number, words):
    assert ordinal_words(number) == words


@pytest.mark.unit
@pytest.mark.parametrize(("text", "words"), [
    ("Marge de 20,00 %.", "Marge de vingt pour cent."),
    ("Marge de 0,90 %.", "Marge de zéro virgule neuf pour cent."),
    ("Liquidité de 1,26.", "Liquidité de un virgule vingt-six."),
    ("Un délai de 80,54 jours.", "Un délai de quatre-vingts virgule cinquante-quatre jours."),
    ("Soit 5,05 points.", "Soit cinq virgule zéro cinq points."),
    ("Un ratio de 1.26.", "Un ratio de un virgule vingt-six."),
    ("Baisse de -3,43 points.", "Baisse de moins trois virgule quarante-trois points."),
    ("Évolution : +20 %", "Évolution, plus vingt pour cent."),
    ("CA de 7 200 000 €.", "chiffre d'affaires de sept millions deux cent mille euros."),
    ("CA de 7\u00a0200\u00a0000\u00a0€.", "chiffre d'affaires de sept millions deux cent mille euros."),
    ("CA de 7\u202f200\u202f000\u202f€.", "chiffre d'affaires de sept millions deux cent mille euros."),
    ("Il reste 2 000 000 €.", "Il reste deux millions d'euros."),
    ("Il reste 1 €.", "Il reste un euro."),
    ("Un café à 1,50 €.", "Un café à un euro cinquante."),
    ("Un timbre à 0,50 €.", "Un timbre à cinquante centimes."),
    ("Soit 1 234,56 euros.", "Soit mille deux cent trente-quatre euros cinquante-six."),
    ("809900 EUR vs 192300 EUR", "huit cent neuf mille neuf cents euros contre cent quatre-vingt-douze mille trois cents euros."),
    ("Dette de 1,1 M€.", "Dette de un virgule un million d'euros."),
    ("Dette de 2,5 M€.", "Dette de deux virgule cinq millions d'euros."),
    ("Dette de 120 k€.", "Dette de cent vingt mille euros."),
    ("Dette de 3 Md€.", "Dette de trois milliards d'euros."),
    ("Budget de 20 $.", "Budget de vingt dollars."),
    ("Entre 30-45 jours.", "Entre trente à quarante-cinq jours."),
    ("Note de 12/20.", "Note de douze sur vingt."),
    ("Un délai de 80 j.", "Un délai de quatre-vingts jours."),
    ("Soit 3 × 500 €.", "Soit trois fois cinq cents euros."),
    ("Environ 2,7 M€ HT/an.", "Environ deux virgule sept millions d'euros hors taxes par an."),
    ("45 €/client, 5 %/an.", "quarante-cinq euros par client, cinq pour cent par an."),
    ("1 facture, 21 actions, 1 client.", "une facture, vingt et une actions, un client."),
    ("Appelez le 01 23 45 67 89.", "Appelez le zéro un vingt-trois quarante-cinq soixante-sept quatre-vingt-neuf."),
])
def test_figures_are_written_as_they_are_said(text, words):
    assert said(text) == words


# A figure must never change: each case below was once said wrong (review of VOI-03)


@pytest.mark.unit
@pytest.mark.parametrize(("text", "words"), [
    ("Résultat net : –45 000 €", "Résultat net, moins quarante-cinq mille euros."),
    ("Résultat net : −45 000 €", "Résultat net, moins quarante-cinq mille euros."),
    ("Marge de \u20115,2 % en N\u20111", "Marge de moins cinq virgule deux pour cent en N moins un."),
    ("Marge de \u20105 %, \u20125 % et \uff0d5 %", "Marge de moins cinq pour cent, moins cinq pour cent et moins cinq pour cent."),
    ("CA 2025 -3 %", "chiffre d'affaires deux mille vingt-cinq moins trois pour cent."),
    ("écart vs N-1 -5 points", "écart contre N moins un moins cinq points."),
    ("27 - 25 = 2 points", "vingt-sept moins vingt-cinq égale deux points."),
    ("entre 30 - 45 jours", "entre trente à quarante-cinq jours."),
    ("une remise de 10 %-15 %", "une remise de dix pour cent à quinze pour cent."),
    ("+/- 5 %", "plus ou moins cinq pour cent."),
    ("Résultat net : (45 000) €", "Résultat net, moins quarante-cinq mille euros."),
    ("La dette (45 000 €) baisse.", "La dette, quarante-cinq mille euros, baisse."),
    ("- **Marge** - 20 %", "Marge, vingt pour cent."),
    ("une évolution de - 20 %", "une évolution de moins vingt pour cent."),
])
def test_a_minus_is_neither_lost_nor_invented(text, words):
    assert said(text) == words


@pytest.mark.unit
@pytest.mark.parametrize(("text", "words"), [
    ("Trésorerie N-1 120 000 €", "Trésorerie N moins un, cent vingt mille euros."),
    ("Client CL-001 840 000 €", "Client CL zéro zéro un, huit cent quarante mille euros."),
    ("CA de 1.083.000 €", "chiffre d'affaires de un million quatre-vingt-trois mille euros."),
    ("Dette de 12.500 €", "Dette de douze mille cinq cents euros."),
    ("Dette de 785 040.00 €", "Dette de sept cent quatre-vingt-cinq mille quarante euros."),
    ("Un ratio de 12.500", "Un ratio de douze virgule cinq."),
    ("0,1582 €/kWh", "zéro virgule un cinq huit deux euro par kWh."),
    ("$7{,}2$ M€", "sept virgule deux millions d'euros."),
    ("5&nbsp;000&nbsp;€", "cinq mille euros."),
    ("levier de 2,3x l'EBE", "levier de deux virgule trois fois l'excédent brut d'exploitation."),
    ("CA de 7,2M", "chiffre d'affaires de sept virgule deux millions."),
    ("Le CA passe de 6 M à 7,2 M. La marge baisse.",
     "Le chiffre d'affaires passe de six millions à sept virgule deux millions. La marge baisse."),
    ("Une dette de 3 Mds et 40 K", "Une dette de trois milliards et quarante mille."),
    ("Budget de 2 millions d'euros", "Budget de deux millions d'euros."),
    ("Budget de 2 milliards d'euros", "Budget de deux milliards d'euros."),
    ("Montant (k€)", "Montant, milliers d'euros."),
    ("En M€", "En millions d'euros."),
    ("Dette de 120 K€", "Dette de cent vingt mille euros."),
    ("840 000 * 3 = 2 520 000 €", "huit cent quarante mille fois trois égale deux millions cinq cent vingt mille euros."),
    ("20 * 5 %", "vingt fois cinq pour cent."),
])
def test_a_figure_never_changes(text, words):
    assert said(text) == words


@pytest.mark.unit
def test_a_long_number_is_not_cut_in_two():
    text = ("Le chiffre d'affaires passe de 6 123 456 € à 7 234 567 € alors que la marge brute passe de 1 523 456 € à "
            "1 434 567 € et que le résultat net passe de 189 234 € à 32 987 € sur la même période.")
    sentences = spoken_sentences(text)
    assert len(sentences) > 1 and all(len(sentence) <= MAX_SENTENCE_CHARS + 1 for sentence in sentences)
    amounts = ("six millions cent vingt-trois mille quatre cent cinquante-six", "un million quatre cent trente-quatre mille",
               "sept millions deux cent trente-quatre mille cinq cent soixante-sept", "trente-deux mille neuf cent")
    for amount in amounts:
        assert any(amount in sentence for sentence in sentences), amount


@pytest.mark.unit
@pytest.mark.parametrize(("text", "words"), [
    ("La liquidité générale est de 1,26 (2 520 000 / 2 000 000).",
     "La liquidité générale est de un virgule vingt-six, calcul affiché à l'écran."),
    ("En 2025, 3/4 des clients paient tard.", "En deux mille vingt-cinq, trois sur quatre des clients paient tard."),
    ("résultat net / CA * 100", "résultat net sur chiffre d'affaires fois cent."),
    ("\\[\n\\text{Marge} = \\frac{CA - Achats}{CA}\n\\]", "formule affichée à l'écran."),
])
def test_a_calculation_does_not_swallow_its_neighbours(text, words):
    assert said(text) == words


@pytest.mark.unit
@pytest.mark.parametrize(("text", "words"), [
    ("25,00 % -> 20,00 %", "vingt-cinq pour cent, vingt pour cent."),
    ("Marge brute ↓ 5 points", "Marge brute en baisse cinq points."),
    ("Créances ▲ 10 %", "Créances en hausse dix pour cent."),
    ("- >= 10 % : accord écrit", "supérieur ou égal à dix pour cent, accord écrit."),
    ("- > 60 jours", "supérieur à soixante jours."),
    ("> Une citation", "Une citation."),
    ("≤ 5 %, < 3 %, ≈ 2 %", "inférieur ou égal à cinq pour cent, inférieur à trois pour cent, environ deux pour cent."),
    ("≠ 1 %, ± 4 %", "différent de un pour cent, plus ou moins quatre pour cent."),
    ("~ 20 % de remise", "environ vingt pour cent de remise."),
    ("par rapport à n-1, N+1 et J+10", "par rapport à n moins un, N plus un et J plus dix."),
    ("¾ des clients, ⅓ des ventes", "trois quarts des clients, un tiers des ventes."),
    ("La marge<br>baisse de <b>5</b> points", "La marge baisse de cinq points."),
    ("J'ai trouvé 3 e-mails de relance.", "J'ai trouvé trois e-mails de relance."),
    ("Soit 5 pts. La marge baisse.", "Soit cinq points. La marge baisse."),
    ("Voir https://exemple.fr. La marge baisse.", "Voir un lien affiché à l'écran. La marge baisse."),
])
def test_signs_keep_their_meaning(text, words):
    assert said(text) == words


@pytest.mark.unit
@pytest.mark.parametrize(("text", "words"), [
    ("Clôture au 31/12/2025.", "Clôture au trente et un décembre deux mille vingt-cinq."),
    ("Depuis le 2026-01-01.", "Depuis le premier janvier deux mille vingt-six."),
    ("Depuis le 2026-03-07.", "Depuis le sept mars deux mille vingt-six."),
    ("Clôture au 31/12/25.", "Clôture au trente et un décembre deux mille vingt-cinq."),
    ("Clôture au 31.12.2025.", "Clôture au trente et un décembre deux mille vingt-cinq."),
    ("Exercice 2024/2025.", "Exercice deux mille vingt-quatre deux mille vingt-cinq."),
    ("Depuis 03/2025.", "Depuis mars deux mille vingt-cinq."),
    ("Le 31/12/1999.", "Le trente et un décembre mille neuf cent quatre-vingt-dix-neuf."),
    ("Appelez le 01.02.03.04.05.", "Appelez le zéro un zéro deux zéro trois zéro quatre zéro cinq."),
    ("Rendez-vous à 14:30.", "Rendez-vous à quatorze heures trente."),
    ("Voir 2025-12-11_commande_fetes.md.", "Voir onze décembre deux mille vingt-cinq commande fetes."),
    ("Le 45/13/2025.", "Le quarante-cinq, treize, deux mille vingt-cinq."),   # not a date
    ("Retards à 30/60/90 jours.", "Retards à trente, soixante, quatre-vingt-dix jours."),
    ("La 1re année.", "La première année."), ("Le 1er janvier.", "Le premier janvier."),
    ("Le 2e client.", "Le deuxième client."), ("Contre 25 % en N-1.", "Contre vingt-cinq pour cent en N moins un."),
    ("Code NAF 46.39B.", "Code NAF quarante-six trente-neuf B."),
    ("Voir p. 2 et n° 7.", "Voir page deux et numéro sept."),
    ("Le client CL-001 pèse 38 %.", "Le client CL zéro zéro un pèse trente-huit pour cent."),
    ("À 14h30, puis à 9 h.", "À quatorze heures trente, puis à neuf heures."), ("À 1 h 05.", "À une heure zéro cinq."),
])
def test_dates_ranks_and_references(text, words):
    assert said(text) == words


# --- Markdown -----------------------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize(("text", "words"), [
    ("**Important** : la *marge* __baisse__.", "Important, la marge baisse."),
    ("***Très*** ~~bien~~ `net_income`.", "Très bien net income."),
    ("Voir [le bilan](https://exemple.fr/a_b?x=1).", "Voir le bilan."),
    ("![courbe des ventes](x.png)", "courbe des ventes."),
    ("Voir https://data.economie.gouv.fr/x_y?z=1 pour la source.", "Voir un lien affiché à l'écran pour la source."),
    ("Écrire à jean.dupont@exemple.fr.", "Écrire à une adresse affichée à l'écran."),
    ("> **Analyse enregistrée** le 27/12/2026", "Analyse enregistrée le vingt-sept décembre deux mille vingt-six."),
    ("La marge (bilan.pdf, p. 2) baisse.", "La marge, bilan, page deux, baisse."),
    ("Source : crm_clients.csv", "Source, crm clients."),
    ("Les extraits internes (rechercher_rag) sont fictifs.", "Les extraits internes sont fictifs."),
    ("L'écart — réel — reste faible…", "L'écart, réel, reste faible."),
    ("Un « bon » résultat, et/ou un “autre”.", "Un bon résultat, et ou un autre."),
    ("A & B > C", "A et B supérieur à C."),
    ("```python\nx = 1\n```", "x égale un."),
])
def test_marks_disappear_and_the_words_stay(text, words):
    assert said(text) == words


@pytest.mark.unit
def test_titles_and_lists_become_sentences():
    text = ("## Ce qui va mal\n- La marge baisse\n* Les clients paient tard !\n1. Relancer les clients\n"
            "2) Revoir les remises\n\n---\n### Quoi faire ?\nAgir")
    assert spoken_sentences(text) == ["Ce qui va mal.", "La marge baisse.", "Les clients paient tard !",
                                      "Relancer les clients.", "Revoir les remises.", "Quoi faire ?", "Agir."]


@pytest.mark.unit
def test_a_table_is_read_line_by_line_with_its_headers():
    text = ("| Poste | N | N-1 |\n|:---|---:|---|\n| Chiffre d'affaires | 7 200 000 € | 6 000 000 € |\n"
            "| Marge brute | 20 % | |\n")
    assert spoken_sentences(text) == [
        "Chiffre d'affaires, N, sept millions deux cent mille euros, N moins un, six millions d'euros.",
        "Marge brute, N, vingt pour cent."]


@pytest.mark.unit
def test_a_loss_in_brackets_and_a_sign_alone_keep_their_meaning_in_a_table():
    text = ("| Poste | Montant | En retard |\n|---|---|---|\n| Résultat net | (45 000) € | ✅ |\n| Ormelac | (1,5 M€) | ❌ |\n"
            "| Quintevel | 12 € | ⚠️ |\n")
    assert spoken_sentences(text) == [
        "Résultat net, Montant, moins quarante-cinq mille euros, En retard, oui.",
        "Ormelac, Montant, moins un virgule cinq million d'euros, En retard, non.",
        "Quintevel, Montant, douze euros."]


@pytest.mark.unit
def test_a_long_table_is_not_read_to_the_end():
    rows = "".join(f"| Client {i} | {i} |\n" for i in range(1, 30))
    sentences = spoken_sentences("| Nom | Rang |\n|---|---|\n" + rows)
    assert len(sentences) == 6
    assert sentences[-1] == "La suite du tableau est à l'écran."


@pytest.mark.unit
@pytest.mark.parametrize(("text", "words"), [
    (r"Une marge de $20{,}00\,\%$ cette année.", "Une marge de vingt pour cent cette année."),
    (r"Soit \(1{,}26\).", "Soit un virgule vingt-six."),
    (r"Calcul : $$\frac{\text{CA}_{N} - \text{CA}_{N-1}}{\text{CA}_{N-1}} \times 100$$",
     "Calcul, formule affichée à l'écran."),
    (r"Calcul : \[ x^2 + y_1 \]", "Calcul, formule affichée à l'écran."),
    ("Formule : (7200000-6000000)/6000000*100.", "Formule, calcul affiché à l'écran."),
])
def test_a_formula_is_not_spelled_out(text, words):
    assert said(text) == words


@pytest.mark.unit
@pytest.mark.parametrize("text", ["🎉", "✅ 👍🏽 🇫🇷 1️⃣".replace("1️⃣", ""), "***", "---", "| | |", "...", "«»", "\n\n", "##"])
def test_nothing_to_say(text):
    assert spoken_sentences(text) == []


@pytest.mark.unit
def test_emojis_are_silent():
    assert said("✅ Bonne trésorerie 👍🏽🎉, mais ⚠️ les clients 🇫🇷 paient tard.") == (
        "Bonne trésorerie, mais les clients paient tard.")


ANSWER = """## Ce qui va mal 😟

Le **taux de marge brute** passe de 25,00 % à *20,00 %* (`bilan.pdf`, p. 2) → à surveiller.

| Poste | N | N-1 |
|---|---|---|
| CA | 7 200 000 € | 6 000 000 € |

1. Revoir les remises & les prix ≥ 10 %
2. Relancer : https://exemple.fr/#relance

$$\\frac{a}{b} \\times 100$$
"""


@pytest.mark.unit
@pytest.mark.parametrize("text", [
    ANSWER, string.punctuation, " ".join(string.punctuation), "a" + "a".join(string.punctuation) + "a",
    "3" + "3".join(string.punctuation) + "3", "†‡§¶©®™°±×÷≈≠≤≥∞√∑µ•◦▪→←↑↓⇒■□●○★☆✓✗½¼²³€£¥¢₿‰←",
    "\u200b\u200d\ufeff\u2028\u202e texte\u00ad caché",
])
def test_no_symbol_is_left_to_be_pronounced(text):
    allowed = set(" .,!?'-")
    for sentence in spoken_sentences(text):
        left = {c for c in sentence if not c.isalpha() and not c.isdigit() and c not in allowed}
        assert left == set(), sentence
        assert "  " not in sentence and sentence == sentence.strip()
        assert sentence[-1] in ".!?" and sentence[0] not in ".,-"
        assert " ." not in sentence and ",," not in sentence and ", ," not in sentence


# --- sentences ------------------------------------------------------------------------------------


@pytest.mark.unit
def test_the_text_is_cut_into_sentences_that_end():
    assert spoken_sentences("Bonjour. La marge baisse ! Pourquoi ?\nLes remises") == [
        "Bonjour.", "La marge baisse !", "Pourquoi ?", "Les remises."]


@pytest.mark.unit
@pytest.mark.parametrize(("text", "words"), [
    ("Cf. le bilan, p. ex. la page 2.", "voir le bilan, par exemple la page deux."),
    ("Un délai de 60 jours max. pour payer.", "Un délai de soixante jours maximum pour payer."),
])
def test_an_abbreviation_is_said_in_full(text, words):
    assert spoken_sentences(text) == [words]


@pytest.mark.unit
def test_an_abbreviation_does_not_cut_a_sentence():
    assert spoken_sentences("M. Girard et Mme Petit relancent, etc. Puis ils partent.") == [
        "Monsieur Girard et Madame Petit relancent, et cetera.", "Puis ils partent."]


@pytest.mark.unit
def test_a_very_long_sentence_is_cut_at_a_pause():
    sentences = spoken_sentences(", ".join(["les clients paient de plus en plus tard"] * 30))
    assert len(sentences) > 3
    assert all(len(sentence) <= 301 for sentence in sentences)
    assert " ".join(sentences).count("les clients") == 30


@pytest.mark.unit
def test_a_text_that_becomes_too_long_says_that_the_rest_is_on_the_screen():
    sentences = spoken_sentences("987654321 " * 499)   # 5 000 characters, ten times more once in words
    assert sum(len(sentence) for sentence in sentences) <= MAX_SPOKEN_CHARS + len(REST_ON_SCREEN)
    assert sentences[-1] == REST_ON_SCREEN


@pytest.mark.security
def test_a_hostile_text_is_cleaned_quickly():
    import time

    started = time.perf_counter()
    for text in ("(/" * 2500, "9" * 5000, "9" * 400 + " k€", "1/2" * 1600, "*" * 5000, "|" * 5000, "$" * 5000, "(" * 5000, "[" * 5000, "1 " * 2500, "_a" * 2500, "`" * 5000,
                 "1/" * 2500, "\\frac{" * 800, "https://" * 600, "a@" * 2500, "- " * 2500, "1,1" * 1600, "#" * 5000):
        spoken_sentences(text)
    assert time.perf_counter() - started < 5

// Names and definitions of the glossary terms (UX-10), in French and in English. General accounting
// definitions, validated with the ticket; no threshold. The terms are found by src/report/glossary.ts.
// Wired in the dictionary as `t.glossary`.

import type { GlossaryTermId } from '../report/glossary.ts'

export interface GlossaryEntry {
  term: string
  definition: string
}

export const FR_GLOSSARY: Record<GlossaryTermId, GlossaryEntry> = {
  revenue: {
    term: 'Chiffre d’affaires (CA)',
    definition: 'Total des ventes de biens et de services de l’année, hors TVA.',
  },
  financial_year: {
    term: 'Exercice',
    definition: 'Période, en général de douze mois, sur laquelle l’entreprise arrête ses comptes ; elle ne commence '
      + 'pas forcément le 1er janvier.',
  },
  period_n: { term: 'N', definition: 'L’exercice analysé.' },
  period_n1: { term: 'N-1', definition: 'L’exercice précédent.' },
  percentage_point: {
    term: 'Point (de pourcentage)',
    definition: 'Écart entre deux pourcentages : passer de 10 % à 12 %, c’est +2 points, et non +2 %.',
  },
  year_end: {
    term: 'Clôture',
    definition: 'Dernier jour de l’exercice ; les montants du bilan sont ceux de ce jour-là.',
  },
  balance_sheet: {
    term: 'Bilan',
    definition: 'Photographie, à la clôture, de ce que l’entreprise possède et de la façon dont c’est financé '
      + '(capitaux propres et dettes).',
  },
  income_statement: {
    term: 'Compte de résultat',
    definition: 'Récapitulatif des produits et des charges de l’exercice ; sa dernière ligne est le résultat net.',
  },
  current_assets: {
    term: 'Actif circulant',
    definition: 'Ce que l’entreprise détient pour son activité courante : stocks, créances et disponibilités '
      + 'notamment.',
  },
  fixed_assets: {
    term: 'Actif immobilisé',
    definition: 'Biens durables de l’entreprise (équipements, bâtiments, logiciels, participations…), comptés ici '
      + 'nets des amortissements.',
  },
  equity: {
    term: 'Capitaux propres (fonds propres)',
    definition: 'L’argent apporté par les associés et les bénéfices laissés dans l’entreprise, moins les pertes.',
  },
  cash: {
    term: 'Trésorerie (disponibilités)',
    definition: 'L’argent immédiatement disponible, en banque ou en caisse.',
  },
  overdraft: {
    term: 'Découvert (concours bancaires courants)',
    definition: 'Crédit de la banque au jour le jour, quand le compte passe en négatif.',
  },
  bank_loans: {
    term: 'Emprunts bancaires',
    definition: 'Prêts accordés par une banque et remboursés par échéances ; ici supposés à plus d’un an, faute '
      + 'd’échéances connues.',
  },
  receivables: {
    term: 'Créances clients',
    definition: 'Sommes que les clients doivent pour des ventes déjà faites et pas encore payées ; elles incluent '
      + 'la TVA.',
  },
  payables: {
    term: 'Dettes fournisseurs',
    definition: 'Sommes dues aux fournisseurs pour des achats déjà reçus et pas encore payés ; elles incluent la '
      + 'TVA.',
  },
  tax_social: {
    term: 'Dettes fiscales et sociales',
    definition: 'Impôts, taxes et cotisations sociales dus et pas encore payés (TVA à reverser, charges sur '
      + 'salaires…).',
  },
  consumed_purchases: {
    term: 'Achats consommés',
    definition: 'Achats de marchandises corrigés de la variation des stocks ; ce ne sont pas exactement les achats '
      + 'facturés de l’année.',
  },
  external_charges: {
    term: 'Charges externes',
    definition: 'Frais payés à d’autres entreprises : loyers, sous-traitance, transport, honoraires, énergie…',
  },
  operating_income: {
    term: 'Résultat d’exploitation',
    definition: 'Ce que rapporte l’activité courante, avant les éléments financiers (intérêts…), les éléments '
      + 'exceptionnels et l’impôt sur les bénéfices.',
  },
  net_income: {
    term: 'Résultat net',
    definition: 'Le bénéfice ou la perte de l’exercice, une fois toutes les charges et tous les produits comptés, '
      + 'impôt compris ; dernière ligne du compte de résultat.',
  },
  vat: {
    term: 'TTC / HT',
    definition: 'Toutes taxes comprises / hors taxes, c’est-à-dire avec ou sans la TVA. Comparer un montant TTC à '
      + 'un montant HT mélange deux bases différentes.',
  },
  ratio: {
    term: 'Ratio',
    definition: 'Un montant divisé par un autre, pour les comparer : 1,5 veut dire que le premier vaut une fois et '
      + 'demie le second.',
  },
  aggregate: {
    term: 'Agrégat (agrégé)',
    definition: 'Un total sur l’ensemble, par exemple tous les clients ensemble, qui ne dit rien de chaque cas pris '
      + 'à part.',
  },
  naf: {
    term: 'Code NAF',
    definition: 'Code de l’Insee qui classe l’activité principale de l’entreprise ; il sert à choisir le secteur de '
      + 'comparaison.',
  },
  siren: {
    term: 'SIREN / SIRET',
    definition: 'Numéros d’identification de l’entreprise (SIREN, 9 chiffres) et de chacun de ses établissements '
      + '(SIRET, 14 chiffres).',
  },
  sector_median: {
    term: 'Médiane du secteur',
    definition: 'Valeur du milieu parmi les entreprises du secteur : la moitié est en dessous, la moitié au-dessus.',
  },
}

export const EN_GLOSSARY: Record<GlossaryTermId, GlossaryEntry> = {
  revenue: { term: 'Revenue', definition: 'Total sales of goods and services for the year, excluding VAT.' },
  financial_year: {
    term: 'Financial year',
    definition: 'The period, usually twelve months, for which the company draws up its accounts; it does not always '
      + 'start on 1 January.',
  },
  period_n: { term: 'N', definition: 'The financial year analysed.' },
  period_n1: { term: 'N-1', definition: 'The previous financial year.' },
  percentage_point: {
    term: 'Percentage point',
    definition: 'The difference between two percentages: going from 10% to 12% is +2 points, not +2%.',
  },
  year_end: {
    term: 'Year-end',
    definition: 'The last day of the financial year; balance sheet amounts are those of that day.',
  },
  balance_sheet: {
    term: 'Balance sheet',
    definition: 'A snapshot, at the year-end, of what the company owns and how it is funded (equity and debts).',
  },
  income_statement: {
    term: 'Income statement',
    definition: 'Summary of the income and expenses of the financial year; its last line is net income.',
  },
  current_assets: {
    term: 'Current assets',
    definition: 'What the company holds for its day-to-day business, such as inventory, receivables and cash.',
  },
  fixed_assets: {
    term: 'Fixed assets',
    definition: 'The company’s long-lasting assets (equipment, buildings, software, holdings…), counted here net of '
      + 'depreciation.',
  },
  equity: { term: 'Equity', definition: 'Money put in by the owners plus profits kept in the company, minus losses.' },
  cash: { term: 'Cash', definition: 'Money immediately available, in the bank or on hand.' },
  overdraft: { term: 'Overdraft', definition: 'Day-to-day credit from the bank, when the account goes negative.' },
  bank_loans: {
    term: 'Bank loans',
    definition: 'Loans from a bank repaid in instalments; assumed here to be due in more than one year, as their due '
      + 'dates are unknown.',
  },
  receivables: {
    term: 'Trade receivables',
    definition: 'Amounts customers owe for sales already made and not yet paid; they include VAT.',
  },
  payables: {
    term: 'Trade payables',
    definition: 'Amounts owed to suppliers for purchases already received and not yet paid; they include VAT.',
  },
  tax_social: {
    term: 'Tax and social security liabilities',
    definition: 'Taxes and social contributions owed and not yet paid (VAT to pay over, payroll charges…).',
  },
  consumed_purchases: {
    term: 'Goods consumed',
    definition: 'Purchases of goods adjusted for the change in inventory; not exactly the purchases invoiced during '
      + 'the year.',
  },
  external_charges: {
    term: 'External charges',
    definition: 'Costs paid to other businesses: rent, subcontracting, transport, fees, energy…',
  },
  operating_income: {
    term: 'Operating income',
    definition: 'What day-to-day business earns, before financial items (interest…), exceptional items and income '
      + 'tax.',
  },
  net_income: {
    term: 'Net income',
    definition: 'The profit or loss for the year, once all expenses and income are counted, tax included; the last '
      + 'line of the income statement.',
  },
  vat: {
    term: 'Including / excluding VAT',
    definition: 'With or without VAT. Comparing an amount including VAT with one excluding VAT mixes two different '
      + 'bases.',
  },
  ratio: {
    term: 'Ratio',
    definition: 'One amount divided by another, to compare them: 1.5 means the first is one and a half times the '
      + 'second.',
  },
  aggregate: {
    term: 'Aggregate',
    definition: 'A total over the whole, for example all customers together, which says nothing about each case on '
      + 'its own.',
  },
  naf: {
    term: 'NAF code',
    definition: 'The INSEE code classifying the company’s main activity; it is used to pick the comparison sector.',
  },
  siren: {
    term: 'SIREN / SIRET',
    definition: 'Identification numbers of the company (SIREN, 9 digits) and of each of its establishments (SIRET, '
      + '14 digits).',
  },
  sector_median: {
    term: 'Sector median',
    definition: 'The middle value among companies in the sector: half are below it, half above.',
  },
}

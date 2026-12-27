// Plain texts of the DAT-04 indicators (UX-10), by indicator_id, in French and in English:
// - `label` and `explanation`: on the card, everyday words, no glossary term, no judgment;
// - `detail`: in the UX-03 panel, the accounting terms and the TTC / HT precision.
// They say nothing that the formulas and assumptions of backend/indicators/registry.py do not say,
// and give no threshold. tests/unit/indicator-texts.test.ts reads the registry: an indicator added
// there without its texts here fails `npm test`. Wired in the dictionary as `t.indicators`.

import type { Lang } from './dictionary.ts'

export type IndicatorId =
  | 'growth.revenue_yoy_pct'
  | 'profitability.gross_margin_pct'
  | 'profitability.operating_margin_pct'
  | 'profitability.net_margin_pct'
  | 'liquidity.current_ratio'
  | 'liquidity.quick_ratio'
  | 'liquidity.working_capital'
  | 'solvency.financial_debt_to_equity'
  | 'solvency.equity_ratio_pct'
  | 'efficiency.receivables_days'
  | 'efficiency.payables_days'
  | 'efficiency.inventory_days'

export interface IndicatorText {
  label: string
  explanation: string
  detail: string
}

export const FR_INDICATORS: Record<IndicatorId, IndicatorText> = {
  'growth.revenue_yoy_pct': {
    label: 'Évolution des ventes sur un an',
    explanation: 'Hausse ou baisse des ventes de cette année par rapport à l’année précédente, en pourcentage : '
      + 'elle montre si l’activité a grandi ou reculé.',
    detail: 'Chiffre d’affaires de l’exercice N comparé à celui de l’exercice N-1 : (chiffre d’affaires N − '
      + 'chiffre d’affaires N-1) / chiffre d’affaires N-1 × 100.',
  },
  'profitability.gross_margin_pct': {
    label: 'Ce qui reste des ventes après le coût des marchandises',
    explanation: 'Part des ventes qui reste une fois déduit le coût des marchandises vendues, avant tous les autres '
      + 'frais : ce que les ventes laissent pour couvrir le reste.',
    detail: 'Chiffre d’affaires moins achats consommés, divisé par le chiffre d’affaires. Les achats consommés '
      + 'intègrent la variation de stock : ce ne sont pas les achats facturés. Le chiffre d’affaires peut inclure '
      + 'des services sans achat de marchandises en face.',
  },
  'profitability.operating_margin_pct': {
    label: 'Ce que rapporte l’activité courante',
    explanation: 'Part des ventes qui reste comme résultat de l’activité courante de l’entreprise, négative en cas '
      + 'de perte.',
    detail: 'Résultat d’exploitation divisé par le chiffre d’affaires, tous deux de l’exercice N.',
  },
  'profitability.net_margin_pct': {
    label: 'Bénéfice final sur les ventes',
    explanation: 'Part des ventes qui reste au final, une fois tout compté : ce que l’entreprise gagne, ou perd si '
      + 'le chiffre est négatif.',
    detail: 'Résultat net divisé par le chiffre d’affaires, tous deux de l’exercice N.',
  },
  'liquidity.current_ratio': {
    label: 'Couverture des dettes à court terme',
    explanation: 'Compare ce que l’entreprise possède à court terme à ce qu’elle doit à court terme (banque au jour '
      + 'le jour, fournisseurs, impôts et cotisations, autres dettes) : 1,5 veut dire 1,50 possédé pour 1 dû.',
    detail: 'Actif circulant divisé par la somme des découverts, des dettes fournisseurs, des dettes fiscales et '
      + 'sociales et des autres dettes, toutes supposées à moins d’un an faute d’échéances connues.',
  },
  'liquidity.quick_ratio': {
    label: 'Couverture des dettes à court terme, sans les stocks',
    explanation: 'Même comparaison que la couverture des dettes à court terme, mais sans compter les stocks, qui '
      + 'doivent encore être vendus avant de rapporter de l’argent.',
    detail: 'Actif circulant moins les stocks, divisé par la somme des découverts, des dettes fournisseurs, des '
      + 'dettes fiscales et sociales et des autres dettes. Seuls les stocks sont retirés de l’actif circulant.',
  },
  'liquidity.working_capital': {
    label: 'Réserve de financement à long terme',
    explanation: 'Argent des propriétaires et prêts de la banque qui reste une fois financés les biens durables de '
      + 'l’entreprise : il montre si ces ressources durables les couvrent, et de combien.',
    detail: 'Capitaux propres plus emprunts bancaires, moins l’actif immobilisé net. Les emprunts bancaires sont '
      + 'supposés à plus d’un an, faute d’échéances connues. Montant en unités monétaires.',
  },
  'solvency.financial_debt_to_equity': {
    label: 'Dette bancaire comparée à l’argent des propriétaires',
    explanation: 'Compare ce que l’entreprise doit à la banque (prêts et crédit au jour le jour) à l’argent apporté '
      + 'ou laissé par ses propriétaires : 0,5 veut dire 0,50 dû à la banque pour 1 des propriétaires.',
    detail: 'Emprunts bancaires plus découverts, divisés par les capitaux propres. La trésorerie n’est pas '
      + 'déduite. Non calculé si les capitaux propres sont négatifs.',
  },
  'solvency.equity_ratio_pct': {
    label: 'Part des biens de l’entreprise financée par ses propriétaires',
    explanation: 'Sur tout ce que possède l’entreprise, la part financée par l’argent de ses propriétaires, apports '
      + 'et bénéfices laissés dans l’entreprise.',
    detail: 'Capitaux propres divisés par le total de l’actif, tous deux à la clôture ; négatif si les capitaux '
      + 'propres le sont.',
  },
  'efficiency.receivables_days': {
    label: 'Argent pas encore reçu des clients, en jours de ventes',
    explanation: 'Ce que les clients doivent encore en fin d’année comptable, exprimé en jours de ventes : un total '
      + 'de tous les clients à une seule date, pas le délai réel de paiement.',
    detail: 'Créances clients à la clôture divisées par le chiffre d’affaires de l’exercice, multipliées par 365. '
      + 'Créances TTC, chiffre d’affaires HT : les deux bases ne sont pas homogènes, et le résultat ne se compare '
      + 'pas à un délai contractuel sans correction de TVA, dont le taux est inconnu. Solde de clôture, pas une '
      + 'moyenne de l’année.',
  },
  'efficiency.payables_days': {
    label: 'Factures fournisseurs pas encore payées, en jours d’achats',
    explanation: 'Ce que l’entreprise doit encore à ses fournisseurs en fin d’année comptable, exprimé en jours '
      + 'd’achats : un solde à une seule date, pas le délai réel de paiement.',
    detail: 'Dettes fournisseurs à la clôture divisées par la somme des achats consommés et des charges externes '
      + 'de l’exercice, multipliées par 365. Dettes TTC, achats HT : les deux montants n’ont pas la même base. '
      + 'Les achats consommés intègrent la variation de stock : ce ne sont pas les achats facturés. Solde de '
      + 'clôture, pas une moyenne de l’année.',
  },
  'efficiency.inventory_days': {
    label: 'Stocks, en jours d’achats',
    explanation: 'Valeur des stocks en fin d’année comptable, exprimée en jours d’achats de marchandises : combien '
      + 'de jours d’achats sont bloqués en stock à cette date.',
    detail: 'Stocks à la clôture divisés par les achats consommés de l’exercice, multipliés par 365. Solde de '
      + 'clôture, pas une moyenne de l’année. Les achats consommés intègrent la variation de stock : ce ne sont '
      + 'pas les achats facturés.',
  },
}

export const EN_INDICATORS: Record<IndicatorId, IndicatorText> = {
  'growth.revenue_yoy_pct': {
    label: 'Change in sales over a year',
    explanation: 'Rise or fall in sales this year compared with the year before, as a percentage: it shows whether '
      + 'the business grew or shrank.',
    detail: 'Revenue of financial year N compared with revenue of financial year N-1: (revenue N − revenue N-1) / '
      + 'revenue N-1 × 100.',
  },
  'profitability.gross_margin_pct': {
    label: 'What sales leave after the cost of goods',
    explanation: 'Share of sales left once the cost of the goods sold is deducted, before any other cost: what '
      + 'sales leave to cover everything else.',
    detail: 'Revenue minus goods consumed, divided by revenue. Goods consumed include the change in inventory: they '
      + 'are not the purchases invoiced. Revenue may include services with no goods bought against them.',
  },
  'profitability.operating_margin_pct': {
    label: 'What day-to-day business earns',
    explanation: 'Share of sales left as the result of the company’s day-to-day business, negative in case of a '
      + 'loss.',
    detail: 'Operating income divided by revenue, both for financial year N.',
  },
  'profitability.net_margin_pct': {
    label: 'Final profit on sales',
    explanation: 'Share of sales left in the end, once everything is counted: what the company earns, or loses if '
      + 'the figure is negative.',
    detail: 'Net income divided by revenue, both for financial year N.',
  },
  'liquidity.current_ratio': {
    label: 'Coverage of short-term debts',
    explanation: 'Compares what the company owns in the short term with what it owes in the short term (day-to-day '
      + 'bank credit, suppliers, taxes and social contributions, other debts): 1.5 means 1.50 owned for every 1 '
      + 'owed.',
    detail: 'Current assets divided by the sum of overdrafts, trade payables, tax and social security liabilities '
      + 'and other liabilities, all assumed due within one year as their due dates are unknown.',
  },
  'liquidity.quick_ratio': {
    label: 'Coverage of short-term debts, without inventory',
    explanation: 'Same comparison as the coverage of short-term debts, but without counting inventory, which still '
      + 'has to be sold before it brings in money.',
    detail: 'Current assets minus inventory, divided by the sum of overdrafts, trade payables, tax and social '
      + 'security liabilities and other liabilities. Only inventory is taken out of current assets.',
  },
  'liquidity.working_capital': {
    label: 'Long-term funding left over',
    explanation: 'Owners’ money and bank lending left once the company’s long-lasting assets are funded: it shows '
      + 'whether these long-term resources cover them, and by how much.',
    detail: 'Equity plus bank loans, minus net fixed assets. Bank loans are assumed due in more than one year, as '
      + 'their due dates are unknown. Amount in currency units.',
  },
  'solvency.financial_debt_to_equity': {
    label: 'Bank debt compared with the owners’ money',
    explanation: 'Compares what the company owes the bank (loans and day-to-day credit) with the money its owners '
      + 'put in or left in: 0.5 means 0.50 owed to the bank for every 1 from the owners.',
    detail: 'Bank loans plus overdrafts, divided by equity. Cash is not deducted. Not computed when equity is '
      + 'negative.',
  },
  'solvency.equity_ratio_pct': {
    label: 'Share of the company’s assets funded by its owners',
    explanation: 'Of everything the company owns, the share funded by its owners’ money, contributions and profits '
      + 'kept in the company.',
    detail: 'Equity divided by total assets, both at the year-end; negative if equity is negative.',
  },
  'efficiency.receivables_days': {
    label: 'Money not yet received from customers, in days of sales',
    explanation: 'What customers still owe at the end of the accounting year, expressed in days of sales: a total '
      + 'of all customers on a single date, not the actual payment time.',
    detail: 'Trade receivables at the year-end divided by the revenue of the financial year, times 365. '
      + 'Receivables including VAT, revenue excluding VAT: the two bases differ, and the result cannot be compared '
      + 'with a contractual payment term without a VAT correction, whose rate is unknown. Closing balance, not an '
      + 'average over the year.',
  },
  'efficiency.payables_days': {
    label: 'Supplier invoices not yet paid, in days of purchases',
    explanation: 'What the company still owes its suppliers at the end of the accounting year, expressed in days '
      + 'of purchases: a balance on a single date, not the actual payment time.',
    detail: 'Trade payables at the year-end divided by the sum of goods consumed and external charges of the '
      + 'financial year, times 365. Payables including VAT, purchases excluding VAT: the two amounts do not share '
      + 'the same basis. Goods consumed include the change in inventory: they are not the purchases invoiced. '
      + 'Closing balance, not an average over the year.',
  },
  'efficiency.inventory_days': {
    label: 'Inventory, in days of purchases',
    explanation: 'Value of inventory at the end of the accounting year, expressed in days of goods purchases: how '
      + 'many days of purchases are tied up in inventory on that date.',
    detail: 'Inventory at the year-end divided by goods consumed in the financial year, times 365. Closing balance, '
      + 'not an average over the year. Goods consumed include the change in inventory: they are not the purchases '
      + 'invoiced.',
  },
}

const BY_LANG: Record<Lang, Record<IndicatorId, IndicatorText>> = { fr: FR_INDICATORS, en: EN_INDICATORS }

// The texts of a registry indicator; null for null or any other id (a CTR-01 line, a benchmark gap,
// an internal column): nothing is invented.
export function indicatorTexts(indicatorId: string | null, lang: Lang): IndicatorText | null {
  if (indicatorId === null || !Object.hasOwn(BY_LANG[lang], indicatorId)) return null
  return BY_LANG[lang][indicatorId as IndicatorId]
}

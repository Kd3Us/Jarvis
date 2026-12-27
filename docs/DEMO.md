# 5-minute demo

Two roles: **Pilot** (clicks) and **Voice** (speaks). One person can do both.
Every command runs in Windows PowerShell, from the repo root.
Architecture: [ARCHITECTURE.md](ARCHITECTURE.md). Decisions: [DECISIONS.md](DECISIONS.md).
Provider: Together AI (default, key `TOGETHER_API_KEY`). Spoken lines (« … ») and screen labels
stay in French, as on screen.

## 1. Checklist (the day before, then 15 minutes before)

The day before:

- [ ] `.\.venv\Scripts\python.exe -m ruff check .` and `.\.venv\Scripts\python.exe -m pytest -q`
      pass (3043 tests).
- [ ] **Backup analysis ready**: a successful analysis of `data\bilan.pdf` (Sorvenac Distribution,
      DAT-11, code NAF `46.39B` typed), saved outside the repo as `..\analyse_demo.json`, plus a spare
      copy (e.g. `..\analyse_demo_copie.json`). An analysis saved with a balance sheet from before
      DAT-11 no longer matches the uploaded PDF. To make it: run a real analysis from the
      React screen (about 2 minutes, Together credits), click « Enregistrer l'analyse » in the
      top bar, then move the downloaded `analyse_echo.json`. (`try_orchestrator.py --save`
      runs only on the alternative provider Groq.)
- [ ] Read it back without key or network:
      `.\.venv\Scripts\python.exe backend\try_orchestrator.py --load ..\analyse_demo.json`.
- [ ] Check that the Streamlit screen starts (section 3).
- [ ] The embeddings model of `rechercher_rag` is cached (README, « Setup »): otherwise the
      first search downloads it (about 470 MB).
- [ ] Enough Together credits (one analysis costs about $0.13 to $0.17; HTTP 402 when they run out).

15 minutes before:

- [ ] `TOGETHER_API_KEY` is filled in `.env`. Never open that file on screen.
- [ ] Build the screen: `cd frontend`, `npm run build`, `cd ..`.
- [ ] Terminal 1: `.\.venv\Scripts\python.exe backend\api.py`, at least one minute before the
      demo: it preloads the embeddings model in the background (about 25 s). Restarting it
      clears the previous analysis kept in memory.
- [ ] Terminal 2: `cd frontend`, then `npm run preview`.
- [ ] Open http://127.0.0.1:5173/?debug=1: the welcome screen shows « Votre bilan parle. Echo
      vous l’explique. ». With `?debug=1`, « Détails techniques » can be shown at 3:55 without
      reloading; without it, that section does not exist.
- [ ] `data\bilan.pdf` is ready in the file explorer, to drag it.
- [ ] The NAF code to type is known: `46.39B` (commerce de gros alimentaire non spécialisé), in the
      field « Code NAF (format 00.00A) » under the upload zone. Leave « SIREN ou SIRET » empty.
- [ ] `docs\ARCHITECTURE.md` is open on GitHub in another tab (diagram).
- [ ] The chat question of the script is the first suggestion of the panel: « Quel est le
      point le plus préoccupant, et d'où vient son chiffre ? » (nothing to paste).
- [ ] Browser zoom set for the projector. Notifications off.

## 2. Script

An analysis takes about 2 minutes (100 to 130 s measured, [D18](DECISIONS.md#d18-together-ai-as-default-provider-one-model-per-role-streamed-calls)):
launched at 0:35, it is usually done between 2:15 and 2:45.

| Time | Pilot | Voice |
|---|---|---|
| 0:00 | Welcome screen. | « Echo analyse le bilan d'une entreprise. Des agents disent ce qui va bien, ce qui va mal et quoi faire, chaque constat avec sa source. L'export du rapport attend une validation humaine. » |
| 0:30 | Drags `data\bilan.pdf` into the large zone « Glissez le PDF de votre bilan ici », types `46.39B` in « Code NAF (format 00.00A) », clicks **Lancer l'analyse** just below. | « Le PDF n'est jamais écrit sur disque. Limites : 5 Mo, 20 pages. Son texte extrait reste en mémoire de l'API jusqu'à la prochaine analyse, et il est envoyé au service d'analyse : c'est pour cela qu'on ne dépose ici qu'un bilan fictif, celui de Sorvenac Distribution, un grossiste alimentaire lyonnais d'une vingtaine de salariés, la même entreprise que les données internes. Son code NAF, 46.39B, est saisi à la main : le bilan est fictif, aucune recherche Sirene n'est faite. » |
| 0:45 | Shows the « Analyse en cours » screen: timer on the right of the band, the « En ce moment » sentence (« Je lis votre bilan… », « Je consulte les données internes… »), then the finished steps, ticked. It follows the real progress events of the API (`progress`, with the tools the model asked for); nothing is announced in advance. | « Cela prend environ deux minutes. L'écran dit ce que Echo fait, d'après les vrais événements de l'analyse : rien n'est inventé ni annoncé à l'avance. » |
| 1:00 | Switches to the `ARCHITECTURE.md` tab, diagram 1. | « L'orchestrateur est un modèle dont les outils sont les quatre agents. C'est lui qui choisit qui appeler et avec quelle mission : aucun ordre n'est écrit dans le code. Chaque agent a ses outils : Bilan lit le document et dispose de l'outil calculer. Son prompt lui demande de faire tous ses calculs avec cet outil ; le code, lui, ne le vérifie pas. » |
| 2:00 | Stays on the tab, section 5 « Guardrails ». | « Ce qui est garanti par le code : l'export n'est jamais exécuté sans validation, les données fictives sont marquées, un constat sans source est refusé, et la section Limites est écrite par le code. Ce qui ne repose que sur un prompt, on vous le dit aussi : par exemple, l'usage de calculer. » |
| 2:45 | Back on the Echo screen. The results are usually there; otherwise waits (fallback plan if nothing at 3:15). | « Seul l'agent Interne tourne sur des données fictives : regardez comment le code le signale. Benchmark, lui, compare aux ratios réels de l'INPI-BCE, publiés sur data.economie.gouv.fr, et seulement les deux marges : les délais clients et fournisseurs ne sont pas comparés, l'INPI les calcule en TTC sur 360 jours. Le chiffre d'affaires qui choisit la tranche de comparaison est transmis par le code, pas deviné par le modèle. Ces ratios sont ceux du dernier exercice complet de la source, 2021 lors de nos essais, et les limites signalent qu'ils sont anciens : la comparaison reste indicative. » |
| ~3:20 | Results shown. Shows the title of the band (it only counts the findings), then « Synthèse et limites » under the three sections. | « Trois sections, puis les limites. Cette section est écrite par le code à partir de l'état réel de l'analyse, pas par le modèle. Sa dernière phrase signale les données fictives. » |
| 3:45 | Shows the source of a Bilan finding. Then an Interne finding with the small « Fictif » badge (hover: « Données fictives : démonstration, pas l'entreprise analysée »). | « Chaque constat a sa source : le document et la partie lue. Le badge "Fictif" signale un constat sur les données internes de démonstration, pas sur le bilan déposé. » |
| 3:55 | « Détails techniques » exists only with `?debug=1` in the address: if needed, add it (http://127.0.0.1:5173/?debug=1) and reload, the API keeps the analysis. At the bottom of the note, opens **Détails techniques**, then shows the **Trace des agents et des outils** (see 2.1) and a `calculer` line of Bilan. | « Voici le chemin réellement suivi. Les calculs faits par l'outil sont ici, formule par formule. » |
| 4:10 | In the bottom bar « Votre accord est requis pour générer le rapport », clicks **Approuver et générer**: the bar shows « Approuvé » and the **Télécharger le rapport (Markdown)** button. Clicks it. | « Le rapport n'existe qu'après cette approbation. L'API refuse de le servir avant, quoi que fasse l'écran. » |
| 4:25 | Clicks the round **Interroger Echo** button at the bottom right: the panel opens above it, the note stays usable. Clicks the first suggested question, presses Enter (see 2.2). | « On peut interroger le compte rendu. L'assistant n'a que trois outils : relire le PDF, calculer, chercher dans les notes internes. Le code n'en inscrit aucun autre : il ne peut ni modifier un constat, ni valider, ni exporter. » |
| ~4:45 | Shows the answer and the source in parentheses. | « Citer ses sources et dire quand une information manque, c'est son prompt qui le demande, le code ne le vérifie pas. Ce que le code garantit, c'est qu'il ne touche à rien. » |
| 4:55 | End. | « Questions ? » |

### 2.1 What to show in the trace

The trace is visible only with `?debug=1` in the address (http://127.0.0.1:5173/?debug=1),
in « Détails techniques », at the bottom of the note. Without it, the screen shows nothing of it.

- Each line is written **at the end** of its call: the tools of an agent appear before the
  `orchestrateur` / `agent_<nom>` line that launched it.
- `bilan` lines: `lire_document` (reading the PDF), several `calculer`, then
  `enregistrer_constats`. It shows that the agent chooses and chains its tools.
- « Arguments » column of the `calculer` lines: the formulas really computed by the tool.
  Do not claim that a figure or formula shown elsewhere comes from `calculer`: only these
  lines prove it. In a real run, a ratio was once computed without the tool
  ([ARCHITECTURE.md §6](ARCHITECTURE.md#6-current-limits)).
- `orchestrateur` lines: `agent_bilan`, `agent_interne`, `agent_benchmark` (after the result
  of `agent_bilan`), `agent_synthese`. It shows that the orchestrator delegates.
- `benchmark` lines: with `46.39B` typed (D31), the code reads the sector ratios itself, with the
  revenue N of the balance sheet, before calling the model: the Benchmark only records its
  findings (`enregistrer_constats`), without `lire_activite` nor `lire_reference_secteur` of its
  own. Expected source of the findings: « Ratios INPI-BCE par secteur, data.economie.gouv.fr,
  classe NAF 4639, exercice 2021, CA 2M-10M, 162 entreprises ; code NAF saisi par l'utilisateur
  (non vérifié auprès de Sirene) », and « Limites » says « Code NAF 46.39B saisi par
  l'utilisateur : non vérifié auprès du répertoire Sirene. ». Expected comparison: gross margin
  25.0 % in N-1 then 20.0 % in N against a median of 20.44 % (above, then under); net margin
  0.44 % in N, under the first quartile (1.30 %). Without a typed code, the agent proposes a code
  from the activity of the balance sheet (46.39B expected, not guaranteed). Each finding names its `indicateur_secteur` (gross or net
  margin: the delays are not compared, D33) and its text ends with « Réserve : … », added by the
  code. Without network, the local copy of real data answers for class 4639: same source, followed by
  the day of the copy, and a « Limites » sentence says so (D32). Without source nor copy, the tool
  result says `disponible: false`: Benchmark records no finding and says so (no fictitious fallback).
- `synthese` / `exporter_rapport` line with the event `en attente`: the export was not run.
  After the approval, an `approuvée` line is added.
- An `erreur` line, if any (listed at the top of « Détails techniques », never as an alert at
  the top of the note): the error went back to the model, which went on. It is not a crash.
  If the analysis is really incomplete, the « Analyse partielle » notice shows at the top.
- The summary of the trace gives the number of steps, model calls and tokens.

### 2.2 The chat sequence

- The suggested question is answered from the report alone, without a tool: it is the
  cheapest in tokens. Do not ask to reread the PDF or to search the notes during the demo.
- Clicking a suggestion fills the field without sending: Enter sends.
- The panel floats above the button (it takes the whole width only below 600 px). Close it
  (✕ button or Escape) to see the whole note again: the conversation is kept.
- If the panel is closed when the answer arrives, the button shows « Réponse prête ».
- The screen shows « Echo réfléchit… » while waiting. If the provider is overloaded, it
  retries at most 2 times, then the screen shows « Service très sollicité ». The question
  stays in the field.
- No answer at 4:50, or « Service très sollicité » banner: say « le service d'analyse est très
  sollicité en ce moment, on reprendra la question après », and conclude. Do not resend the
  question during the demo.
- During the question, « Lancer l'analyse », loading and validation are greyed out: on
  purpose (one action at a time).

### 2.3 Likely questions

- **« Où est la preuve qu'il n'y a pas de pipeline ? »** `run_analysis` calls the orchestrator
  once, and the agents are tools (`AgentTool`, `orchestrator.py`).
  See [ARCHITECTURE.md §4](ARCHITECTURE.md#4-why-it-is-agentic).
- **« Et si le modèle invente ? »** A source is required, but the code does not check that it
  is right. The limits are listed in [ARCHITECTURE.md §6](ARCHITECTURE.md#6-current-limits).
- **« D'où vient le chiffre d'affaires de la comparaison ? »** The code reads it from the
  growth formula of a Bilan finding (fallback: the shared denominator of its ratio
  formulas); nothing found, no comparison, and « Limites » says so
  ([DECISIONS.md D20](DECISIONS.md#d20-revenue-n-and-limites-written-by-the-code-trace-behind-debug1)).
- **« Où partent les données du bilan ? »** The PDF is never written to disk. Its extracted
  text stays in the API memory until the next analysis (for the chat), and it is sent to
  Together (and, for a passthrough model, to the host of that model) for the analysis, then
  each time the chat rereads it. The demo data is fictitious. See
  [DECISIONS.md D7](DECISIONS.md#d7-documents-kept-in-memory-size-and-page-limits).
- **« Combien ça coûte ? »** About 2 minutes, about 21 model calls, 70 000 to 95 000 tokens,
  about $0.13 to $0.17 per analysis (D18).
- **« Le chat peut-il valider l'export ? »** No, and the code guarantees it: its registry holds
  only three read tools ([DECISIONS.md D14](DECISIONS.md#d14-read-only-text-chat-about-the-report)).
- **« Les défauts connus ? »** Listed in the same section: Bilan agent defects, fictitious
  data, chat limits.

## 3. Fallback plan

Use it in this order as soon as one of these happens: the « Service très sollicité » banner,
the analysis not finished at 3:15, or an error shown. The error panels for quota, credit,
access, unknown model or refused key also have an **Ouvrir une analyse enregistrée** button,
which does the same as step 1.

1. **Saved analysis (plan B)**: in the top bar, click **Charger une analyse** and choose
   `..\analyse_demo.json`. Say: « Voici la même analyse, enregistrée hier. La mention
   "Analyse enregistrée", en haut, le signale, et aucun appel au modèle n'a lieu. »
   The validation is « en attente » again in the bottom bar: Approuver, then Télécharger le
   rapport, as in the script. The chat also works on a reloaded analysis, but it calls the
   provider and cannot reread the PDF: if the provider is the problem, skip the chat sequence.
2. **Spare copy**, if `..\analyse_demo.json` is missing or refused: **Charger une analyse**
   again with the spare copy (`..\analyse_demo_copie.json`). The React screen no longer has
   an « Exemple fictif » button.
3. **Streamlit screen**, if the React screen or the API does not answer. It does not go through
   the API. In a new terminal, at the repo root:
   `.\.venv\Scripts\python.exe -m streamlit run backend\app.py`.
   In the « Analyse enregistrée » column, drop `..\analyse_demo.json`. Last resort, with no
   saved file at all: « Essayer avec l'exemple fictif » (only fictitious findings, and an
   outdated trace: say it). Then « Validation humaine », **Approuver**, and
   **Télécharger le rapport (Markdown)**. The trace is in the expander « Trace : agents et
   outils appelés, dans l'ordre ».

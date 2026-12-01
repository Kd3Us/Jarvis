# Démo de 5 minutes

Deux rôles : **Pilote** (clique) et **Voix** (parle). Une seule personne peut tenir les deux.
Toutes les commandes se lancent dans Windows PowerShell, depuis la racine du repo.
Architecture : [ARCHITECTURE.md](ARCHITECTURE.md). Choix : [DECISIONS.md](DECISIONS.md).

## 1. Liste de vérification (la veille, puis 15 minutes avant)

La veille :

- [ ] `.\.venv\Scripts\python.exe -m ruff check .` et `.\.venv\Scripts\python.exe -m pytest -q`
      passent (548 tests).
- [ ] **Analyse de secours prête** : une analyse réussie de `data\bilan.pdf`, enregistrée
      hors du repo dans `..\analyse_demo.json`. Elle consomme du quota :
      `.\.venv\Scripts\python.exe backend\try_orchestrator.py --document data\bilan.pdf --save ..\analyse_demo.json`
      (ou bouton « Enregistrer cette analyse (JSON) » de l'écran, puis déplacer le fichier).
- [ ] La relire : `.\.venv\Scripts\python.exe backend\try_orchestrator.py --load ..\analyse_demo.json`.
- [ ] Vérifier que l'écran Streamlit démarre (section 3).

15 minutes avant :

- [ ] `GROQ_KEY` est rempli dans `.env`. Ne jamais ouvrir ce fichier à l'écran.
- [ ] Construire l'écran : `cd frontend`, `npm run build`, `cd ..`.
- [ ] Terminal 1 : `.\.venv\Scripts\python.exe backend\api.py`. Le redémarrer efface
      l'analyse précédente gardée en mémoire.
- [ ] Terminal 2 : `cd frontend`, puis `npm run preview`.
- [ ] Ouvrir http://127.0.0.1:5173 : l'écran affiche « Analyse du bilan d'une entreprise ».
- [ ] `data\bilan.pdf` est prêt dans l'explorateur de fichiers, pour le glisser.
- [ ] `docs\ARCHITECTURE.md` est ouvert sur GitHub dans un autre onglet (schéma).
- [ ] Aucune analyse réelle lancée dans les 2 minutes précédentes (quota par minute).
- [ ] Zoom du navigateur réglé pour le projecteur. Notifications coupées.

## 2. Script

| Temps | Pilote | Voix |
|---|---|---|
| 0:00 | Écran d'accueil affiché. | « Jarvis analyse le bilan d'une entreprise. Des agents disent ce qui va bien, ce qui va mal et quoi faire, chaque constat avec sa source. L'export du rapport attend une validation humaine. » |
| 0:30 | Glisse `data\bilan.pdf` dans « Dossier », clique **Lancer l'analyse**. | « Le PDF reste en mémoire, il n'est jamais écrit sur disque. Limites : 5 Mo, 20 pages. Son texte extrait est envoyé à Groq pour l'analyse : c'est pour cela qu'on ne dépose ici qu'un bilan fictif, celui d'Orion Logistique. » |
| 0:45 | Montre l'écran « Analyse en cours » : chrono, agent courant, appels par agent. | « Comptez environ 3 minutes : nous sommes sur l'offre gratuite de Groq, limitée à 8 000 tokens par minute. » |
| 1:00 | Bascule sur l'onglet `ARCHITECTURE.md`, schéma 1. | « L'orchestrateur est un modèle dont les outils sont les quatre agents. C'est lui qui choisit qui appeler et avec quelle mission : aucun ordre n'est écrit dans le code. Chaque agent a ses outils : Bilan lit le document et dispose de l'outil calculer. Son prompt lui demande de faire tous ses calculs avec cet outil ; le code, lui, ne le vérifie pas. » |
| 2:00 | Reste sur l'onglet, section 5 « Garde-fous ». | « Ce qui est garanti par le code : l'export n'est jamais exécuté sans validation, les données fictives sont marquées, un constat sans source est refusé. Ce qui ne repose que sur un prompt, on vous le dit aussi : par exemple, l'usage de calculer. » |
| 2:45 | Revient sur l'écran Jarvis. Attend la fin. | « Interne et Benchmark tournent encore sur des données fictives : regardez comment le code les signale. » |
| ~3:30 | Résultats affichés. Montre « Synthèse et limites », puis le bandeau « Spécimen : données fictives ». | « Trois sections. La dernière ligne sur les données fictives est ajoutée par le code, pas par le modèle. » |
| 3:50 | Montre la source d'un constat de Bilan. Puis un constat avec le badge « Fictif ». | « Chaque constat a sa source : le document et la partie lue. » |
| 4:10 | Déplie **Trace des agents et des outils** (voir 2.1). Montre les lignes `calculer` de Bilan et leurs arguments. | « Voici le chemin réellement suivi. Les calculs faits par l'outil sont ici, formule par formule. » |
| 4:35 | Dans « Validation humaine », clique **Approuver**, puis **Télécharger le rapport (Markdown)**. | « Le rapport n'existe qu'après cette approbation. L'API refuse de le servir avant, quoi que fasse l'écran. » |
| 5:00 | Fin. | « Questions ? » |

### 2.1 Quoi montrer dans la trace

- Chaque ligne est écrite **à la fin** de son appel : les outils d'un agent apparaissent
  avant la ligne `orchestrateur` / `agent_<nom>` qui l'a lancé.
- Lignes `bilan` : `lire_document` (lecture du PDF), plusieurs `calculer`, puis
  `enregistrer_constats`. Cela prouve que l'agent choisit et enchaîne ses outils.
- Colonne « Arguments » des lignes `calculer` : les formules réellement calculées par l'outil.
  Ne pas affirmer qu'un chiffre ou une formule affichés ailleurs viennent de `calculer` :
  seules ces lignes le prouvent. En exécution réelle, un ratio a été calculé sans l'outil
  ([ARCHITECTURE.md §6](ARCHITECTURE.md#6-limites-actuelles)).
- Lignes `orchestrateur` : `agent_bilan`, `agent_interne`, `agent_benchmark`,
  `agent_synthese`. Cela prouve que c'est l'orchestrateur qui délègue.
- Ligne `synthese` / `exporter_rapport` avec l'événement `en attente` : l'export n'a pas été
  exécuté. Après l'approbation, une ligne `approuvée` s'ajoute.
- Une ligne `erreur`, si elle apparaît (signalée en haut dans « Erreurs dans la trace ») :
  l'erreur a été renvoyée au modèle, qui a continué. Ce n'est pas un plantage.
- Le résumé de la trace donne le nombre d'appels au modèle et de tokens.

### 2.2 Questions probables

- **« Où est la preuve qu'il n'y a pas de pipeline ? »** `run_analysis` appelle une seule
  fois l'orchestrateur, et les agents sont des outils (`AgentTool`, `orchestrator.py`).
  Voir [ARCHITECTURE.md §4](ARCHITECTURE.md#4-pourquoi-cest-agentique).
- **« Et si le modèle invente ? »** Une source est obligatoire, mais son exactitude n'est
  pas vérifiée par le code. Les limites sont listées dans
  [ARCHITECTURE.md §6](ARCHITECTURE.md#6-limites-actuelles).
- **« Où partent les données du bilan ? »** Le PDF n'est jamais écrit sur disque, mais le
  texte extrait est envoyé à Groq, le fournisseur du modèle, pour l'analyse. Les données de
  démo sont fictives. Voir [DECISIONS.md D7](DECISIONS.md#d7-documents-gardés-en-mémoire-limites-de-taille-et-de-pages).
- **« Les défauts connus ? »** Ils sont listés dans la même section : défauts de l'agent
  Bilan, données fictives, RAG non intégré.

## 3. Plan de secours

À utiliser dans cet ordre, dès que l'un des cas suivants se présente : la bannière « Quota
Groq atteint », l'analyse pas finie à 3:45, ou une erreur affichée.

1. **Analyse enregistrée** : dans « Analyse enregistrée », cliquer **Charger une analyse
   (JSON)** et choisir `..\analyse_demo.json`. Dire : « Voici la même analyse, enregistrée
   hier. Le bandeau "Analyse enregistrée" le signale, et aucun appel au modèle n'a lieu. »
   La validation est de nouveau « en attente » : Approuver, puis Télécharger le rapport,
   comme dans le script.
2. **Exemple fictif**, si le fichier manque : bouton **Essayer avec l'exemple fictif**. Il
   ne montre que des constats fictifs. Le dire.
3. **Écran Streamlit**, si l'écran React ou l'API ne répond pas. Il ne passe pas par l'API.
   Dans un nouveau terminal, à la racine du repo :
   `.\.venv\Scripts\python.exe -m streamlit run backend\app.py`.
   Dans la colonne « Analyse enregistrée », déposer `..\analyse_demo.json`, ou cliquer
   « Essayer avec l'exemple fictif ». Puis « Validation humaine », **Approuver**, et
   **Télécharger le rapport (Markdown)**. La trace est dans l'onglet dépliable « Trace :
   agents et outils appelés, dans l'ordre ».

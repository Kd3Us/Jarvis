# Démo de 5 minutes

Deux rôles : **Pilote** (clique) et **Voix** (parle). Une seule personne peut tenir les deux.
Toutes les commandes se lancent dans Windows PowerShell, depuis la racine du repo.
Architecture : [ARCHITECTURE.md](ARCHITECTURE.md). Choix : [DECISIONS.md](DECISIONS.md).
Depuis JAR-02, le fournisseur par défaut est Together AI (clé `TOGETHER_API_KEY` ; Groq reste
possible avec `LLM_PROVIDER=groq` et `GROQ_KEY`) : les mentions de Groq ci-dessous décrivent
l'état précédent, en attendant la mise à jour de ce script.

## 1. Liste de vérification (la veille, puis 15 minutes avant)

La veille :

- [ ] `.\.venv\Scripts\python.exe -m ruff check .` et `.\.venv\Scripts\python.exe -m pytest -q`
      passent (854 tests).
- [ ] **Analyse de secours prête** : une analyse réussie de `data\bilan.pdf`, enregistrée
      hors du repo dans `..\analyse_demo.json`. **À refaire avec le nouveau bilan de Mirabel
      Équipements (MVP-21)** : une analyse enregistrée avec l'ancien bilan (Orion Logistique)
      ne correspond plus au PDF déposé. Elle consomme du quota :
      `.\.venv\Scripts\python.exe backend\try_orchestrator.py --document data\bilan.pdf --save ..\analyse_demo.json`
      (ou bouton « Enregistrer l'analyse » de la barre du haut, puis déplacer le fichier).
- [ ] La relire : `.\.venv\Scripts\python.exe backend\try_orchestrator.py --load ..\analyse_demo.json`.
- [ ] Vérifier que l'écran Streamlit démarre (section 3).
- [ ] Le modèle d'embeddings de `rechercher_rag` est en cache (README, « Setup ») : sinon la
      première recherche le télécharge (environ 470 Mo).

15 minutes avant :

- [ ] `GROQ_KEY` est rempli dans `.env`. Ne jamais ouvrir ce fichier à l'écran.
- [ ] Construire l'écran : `cd frontend`, `npm run build`, `cd ..`.
- [ ] Terminal 1 : `.\.venv\Scripts\python.exe backend\api.py`. Le redémarrer efface
      l'analyse précédente gardée en mémoire.
- [ ] Terminal 2 : `cd frontend`, puis `npm run preview`.
- [ ] Ouvrir http://127.0.0.1:5173 : l'écran affiche « Analyse du bilan d'une entreprise ».
      Pour montrer la trace à 3:55 sans recharger, ouvrir plutôt http://127.0.0.1:5173/?debug=1 :
      « Détails techniques » n'apparaît qu'avec ce paramètre.
- [ ] `data\bilan.pdf` est prêt dans l'explorateur de fichiers, pour le glisser.
- [ ] `docs\ARCHITECTURE.md` est ouvert sur GitHub dans un autre onglet (schéma).
- [ ] Aucune analyse réelle ni question au chat dans les 2 minutes précédentes (quota par minute).
- [ ] La question de chat du script est la première suggestion du panneau : « Quel est le
      point le plus préoccupant, et d'où vient son chiffre ? » (rien à coller).
- [ ] Zoom du navigateur réglé pour le projecteur. Notifications coupées.

## 2. Script

| Temps | Pilote | Voix |
|---|---|---|
| 0:00 | Écran d'accueil affiché. | « Jarvis analyse le bilan d'une entreprise. Des agents disent ce qui va bien, ce qui va mal et quoi faire, chaque constat avec sa source. L'export du rapport attend une validation humaine. » |
| 0:30 | Glisse `data\bilan.pdf` dans la grande zone « Glissez le PDF du bilan ici », clique **Lancer l'analyse** juste en dessous. | « Le PDF n'est jamais écrit sur disque. Limites : 5 Mo, 20 pages. Son texte extrait reste en mémoire de l'API jusqu'à la prochaine analyse, et il est envoyé au service d'analyse : c'est pour cela qu'on ne dépose ici qu'un bilan fictif, celui de Mirabel Équipements, la même entreprise que les données internes. » |
| 0:45 | Montre l'écran « Analyse en cours » : chrono à droite du bandeau, la phrase « En ce moment » (« Je lis votre bilan… », « Je calcule vos ratios financiers… »), puis les étapes terminées, cochées. Elle suit les vrais événements de l'API, rien n'est annoncé à l'avance. | « Cela prend en général entre 2 et 3 minutes. L'écran dit ce que Jarvis fait, d'après les vrais événements de l'analyse : rien n'est inventé ni annoncé à l'avance. » |
| 1:00 | Bascule sur l'onglet `ARCHITECTURE.md`, schéma 1. | « L'orchestrateur est un modèle dont les outils sont les quatre agents. C'est lui qui choisit qui appeler et avec quelle mission : aucun ordre n'est écrit dans le code. Chaque agent a ses outils : Bilan lit le document et dispose de l'outil calculer. Son prompt lui demande de faire tous ses calculs avec cet outil ; le code, lui, ne le vérifie pas. » |
| 2:00 | Reste sur l'onglet, section 5 « Garde-fous ». | « Ce qui est garanti par le code : l'export n'est jamais exécuté sans validation, les données fictives sont marquées, un constat sans source est refusé. Ce qui ne repose que sur un prompt, on vous le dit aussi : par exemple, l'usage de calculer. » |
| 2:45 | Revient sur l'écran Jarvis. Attend la fin. | « Seul l'agent Interne tourne encore sur des données fictives : regardez comment le code le signale. Benchmark, lui, compare aux ratios réels de l'INPI-BCE. Ils datent de l'exercice le plus récent retenu dans la source, 2021 lors de nos essais : la comparaison reste indicative. » |
| ~3:30 | Résultats affichés. Montre le titre du bandeau (il ne fait que compter les constats), puis « Synthèse et limites » sous les trois sections. | « Trois sections, puis les limites. Cette section est écrite par le code à partir de l'état réel de l'analyse, pas par le modèle. Sa dernière phrase signale les données fictives. » |
| 3:45 | Montre la source d'un constat de Bilan. Puis un constat d'Interne avec le petit badge « Fictif » (survol : « Données fictives : démonstration, pas l'entreprise analysée »). | « Chaque constat a sa source : le document et la partie lue. Le badge "Fictif" signale un constat sur les données internes de démonstration, pas sur le bilan déposé. » |
| 3:55 | « Détails techniques » n'apparaît qu'avec `?debug=1` dans l'adresse : si besoin, ajoute-le (http://127.0.0.1:5173/?debug=1) et recharge, l'API garde l'analyse. En bas de la note, déplie **Détails techniques**, puis montre la **Trace des agents et des outils** (voir 2.1) et une ligne `calculer` de Bilan. | « Voici le chemin réellement suivi. Les calculs faits par l'outil sont ici, formule par formule. » |
| 4:10 | Dans la barre du bas « Votre accord est requis pour générer le rapport », clique **Approuver et générer** : la barre affiche « Approuvé » et le bouton **Télécharger le rapport (Markdown)**. Clique-le. | « Le rapport n'existe qu'après cette approbation. L'API refuse de le servir avant, quoi que fasse l'écran. » |
| 4:25 | Clique **Interroger Jarvis**, à droite dans le bandeau du haut : le panneau s'ouvre à droite, le rapport reste lisible. Clique la première question suggérée, appuie sur Entrée (voir 2.2). | « On peut interroger le compte rendu. L'assistant n'a que trois outils : relire le PDF, calculer, chercher dans les notes internes. Le code n'en inscrit aucun autre : il ne peut ni modifier un constat, ni valider, ni exporter. » |
| ~4:45 | Montre la réponse et la source entre parenthèses. | « Citer ses sources et dire quand une information manque, c'est son prompt qui le demande, le code ne le vérifie pas. Ce que le code garantit, c'est qu'il ne touche à rien. » |
| 4:55 | Fin. | « Questions ? » |

### 2.1 Quoi montrer dans la trace

La trace n'est visible qu'en ajoutant `?debug=1` à l'adresse (http://127.0.0.1:5173/?debug=1),
dans « Détails techniques », en bas de la note. Sans ce paramètre, l'écran n'en montre rien.

- Chaque ligne est écrite **à la fin** de son appel : les outils d'un agent apparaissent
  avant la ligne `orchestrateur` / `agent_<nom>` qui l'a lancé.
- Lignes `bilan` : `lire_document` (lecture du PDF), plusieurs `calculer`, puis
  `enregistrer_constats`. Cela prouve que l'agent choisit et enchaîne ses outils.
- Colonne « Arguments » des lignes `calculer` : les formules réellement calculées par l'outil.
  Ne pas affirmer qu'un chiffre ou une formule affichés ailleurs viennent de `calculer` :
  seules ces lignes le prouvent. En exécution réelle, un ratio a été calculé sans l'outil
  ([ARCHITECTURE.md §6](ARCHITECTURE.md#6-limites-actuelles)).
- Lignes `orchestrateur` : `agent_bilan`, `agent_interne`, `agent_benchmark` (toujours après
  le résultat de `agent_bilan`), `agent_synthese`. Cela prouve que c'est l'orchestrateur qui
  délègue.
- Lignes `benchmark` : `lire_activite`, puis `lire_reference_secteur` avec le code NAF proposé
  (46.69C attendu pour Mirabel). Source attendue des constats : « Ratios INPI-BCE par secteur,
  data.economie.gouv.fr, classe NAF 4669, exercice AAAA, CA 2M-10M, N entreprises ». Sans
  réseau, le résultat de l'outil indique `disponible: false` : Benchmark n'enregistre aucun
  constat et le dit (pas de repli fictif).
- Ligne `synthese` / `exporter_rapport` avec l'événement `en attente` : l'export n'a pas été
  exécuté. Après l'approbation, une ligne `approuvée` s'ajoute.
- Une ligne `erreur`, si elle apparaît (listée en tête des « Détails techniques », avec `?debug=1`, jamais en
  alerte en haut de la note) : l'erreur a été renvoyée au modèle, qui a continué. Ce n'est
  pas un plantage. Si l'analyse est vraiment incomplète, l'avis « Analyse partielle »
  s'affiche en haut.
- Le résumé de la trace donne le nombre d'appels au modèle et de tokens.

### 2.2 La séquence de chat

- La question suggérée se répond avec le compte rendu seul, sans outil : c'est la moins
  coûteuse en tokens. Ne pas demander de relire le PDF ni de chercher dans les notes en démo.
- Cliquer une suggestion remplit le champ sans envoyer : c'est Entrée qui envoie.
- Sur le projecteur, si la largeur affichée est sous 1 100 px, le panneau prend tout l'écran :
  le fermer (bouton ✕ ou Échap) pour revenir au rapport, la conversation est gardée.
- Si le panneau est fermé quand la réponse arrive, le bouton affiche le tampon « Réponse prête ».
- L'écran affiche « Jarvis réfléchit… » pendant l'attente. Juste après l'analyse, le quota
  Groq peut ralentir la réponse : le SDK réessaie au plus 2 fois, puis l'écran affiche
  « Service très sollicité ». La question reste dans le champ.
- Pas de réponse à 4:50, ou bannière « Service très sollicité » : dire « le service d'analyse
  est très sollicité en ce moment, on reprendra la question après », et conclure. Ne pas renvoyer la question pendant la démo.
- Pendant la question, « Lancer l'analyse », les chargements et la validation sont grisés :
  c'est voulu (une seule action à la fois).

### 2.3 Questions probables

- **« Où est la preuve qu'il n'y a pas de pipeline ? »** `run_analysis` appelle une seule
  fois l'orchestrateur, et les agents sont des outils (`AgentTool`, `orchestrator.py`).
  Voir [ARCHITECTURE.md §4](ARCHITECTURE.md#4-pourquoi-cest-agentique).
- **« Et si le modèle invente ? »** Une source est obligatoire, mais son exactitude n'est
  pas vérifiée par le code. Les limites sont listées dans
  [ARCHITECTURE.md §6](ARCHITECTURE.md#6-limites-actuelles).
- **« Où partent les données du bilan ? »** Le PDF n'est jamais écrit sur disque. Son texte
  extrait reste en mémoire de l'API jusqu'à la prochaine analyse (pour le chat), et il est
  envoyé au service d'analyse pour l'analyse, puis à chaque relecture par le chat. Les données de démo sont fictives. Voir [DECISIONS.md D7](DECISIONS.md#d7-documents-gardés-en-mémoire-limites-de-taille-et-de-pages).
- **« Le chat peut-il valider l'export ? »** Non, et c'est garanti par le code : son registre
  ne contient que trois outils de lecture ([DECISIONS.md D14](DECISIONS.md#d14-chat-texte-sur-le-compte-rendu-en-lecture-seule)).
- **« Les défauts connus ? »** Ils sont listés dans la même section : défauts de l'agent
  Bilan, données fictives, limites du chat.

## 3. Plan de secours

À utiliser dans cet ordre, dès que l'un des cas suivants se présente : la bannière « Service
très sollicité » (quota Groq), l'analyse pas finie à 3:45, ou une erreur affichée. Les
panneaux d'erreur de quota, de crédit ou d'accès ont aussi un bouton **Ouvrir une analyse
enregistrée**, qui fait la même chose que l'étape 1.

1. **Analyse enregistrée** : dans la barre du haut, cliquer **Charger une analyse** et
   choisir `..\analyse_demo.json`. Dire : « Voici la même analyse, enregistrée
   hier. La mention "Analyse enregistrée", en haut, le signale, et aucun appel au modèle n'a lieu. »
   La validation est de nouveau « en attente » dans la barre du bas : Approuver, puis
   Télécharger le rapport, comme dans le script. Le chat marche aussi sur une analyse rechargée, mais il appelle
   Groq et ne peut pas relire le PDF : si le quota est le problème, sauter la séquence de chat.
2. **Exemple fictif**, si le fichier manque : bouton **Exemple fictif** de la barre du haut
   (ou **Essayer avec l'exemple fictif** sur l'écran d'accueil). Il
   ne montre que des constats fictifs. Le dire.
3. **Écran Streamlit**, si l'écran React ou l'API ne répond pas. Il ne passe pas par l'API.
   Dans un nouveau terminal, à la racine du repo :
   `.\.venv\Scripts\python.exe -m streamlit run backend\app.py`.
   Dans la colonne « Analyse enregistrée », déposer `..\analyse_demo.json`, ou cliquer
   « Essayer avec l'exemple fictif ». Puis « Validation humaine », **Approuver**, et
   **Télécharger le rapport (Markdown)**. La trace est dans l'onglet dépliable « Trace :
   agents et outils appelés, dans l'ordre ».

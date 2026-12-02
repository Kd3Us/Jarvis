# Journal des décisions

Chaque décision suit le même format : contexte, choix, conséquence, limite. « À compléter »
signale une information que l'équipe n'a pas encore fournie. Architecture d'ensemble :
[ARCHITECTURE.md](ARCHITECTURE.md).

| N° | Décision |
|---|---|
| D1 | Les spécialistes sont des outils de l'orchestrateur |
| D2 | Appel d'outils via Groq, modèle configuré dans `config.py` |
| D3 | Contrat des constats, source obligatoire |
| D4 | Validation humaine avant export, appliquée par le code |
| D5 | Données fictives marquées et tenues à l'écart par le code |
| D6 | Pas de constat de Synthèse sans constat non fictif |
| D7 | Documents gardés en mémoire, limites de taille et de pages |
| D8 | Constats contenant des caractères de contrôle rejetés |
| D9 | Moins d'appels et moins de tokens (quota de 8 000 tokens par minute) |
| D10 | Analyses enregistrées comme secours, décisions remises « en attente » |
| D11 | Interface React avec une API FastAPI locale, Streamlit en secours |
| D12 | Calculs confiés à l'outil `calculer` |
| D13 | Tests écrits avant l'implémentation |
| D14 | Chat texte sur le compte rendu, en lecture seule |
| D15 | Prévision des requêtes à partir des tokens réels, seuil de 7 000 |
| D16 | Une seule entreprise : Mirabel, PDF généré, `.gitattributes` |
| D17 | Benchmark sur les ratios sectoriels INPI-BCE, sans repli fictif pour l'instant (repli reporté) |
| D18 | Fournisseur Together AI par défaut, un modèle par rôle, appels en streaming |
| D19 | Un spécialiste enregistre toujours : dernier tour en mode final, 8 tours, CA obligatoire, mots anglais remplacés |

---

## D1. Les spécialistes sont des outils de l'orchestrateur

- **Contexte** : règle du projet, aucun pipeline figé. C'est le modèle qui doit décider
  quels agents appeler et dans quel ordre.
- **Choix** : chaque spécialiste devient un outil `agent_<nom>` avec un seul argument
  `mission` (`AgentTool`, [orchestrator.py](../backend/agents/orchestrator.py)). Les seuls
  outils de l'orchestrateur sont ces agents. Tous partagent le même `RunState`. Un
  spécialiste ne peut pas appeler un autre agent (`validate_spec`).
- **Conséquence** : ajouter ou retirer un agent revient à modifier `ACTIVE_SPECIALISTS`.
  L'orchestrateur reçoit un résultat compact (4 000 caractères au plus) et les constats
  complets restent dans le `RunState`. Un agent en échec n'arrête pas les autres : le
  résultat est marqué incomplet.
- **Limite** : l'ordre (Synthèse en dernier) n'est demandé que par le prompt. Les appels
  demandés dans une même réponse du modèle sont exécutés l'un après l'autre, pas en
  parallèle. Deux analyses peuvent suivre des chemins différents.
- **Alternatives écartées** : À compléter.

## D2. Appel d'outils via Groq, modèle configuré dans `config.py`

- **Contexte** : le projet part du dépôt fourni par le professeur, déjà basé sur Groq.
- **Choix** : adaptateur `GroqLLMProvider` ([groq_provider.py](../backend/providers/groq_provider.py))
  derrière l'interface `LLMProvider` ([base.py](../backend/providers/base.py)). Modèle par
  défaut : `qwen/qwen3.8-27b` (`LLM_MODEL`, [config.py](../backend/config.py)), dont l'équipe
  a vérifié qu'il gère l'appel d'outils. `reasoning_effort` vaut `none` par défaut, et les
  deux réglages se changent dans `.env`. Un seul moyen de créer le client :
  `build_groq_client()` / `build_agent_llm()`.
- **Conséquence** : `max_tokens=4096` par appel. Une seule relance sur l'erreur Groq
  `tool_use_failed`. Le SDK retente lui-même les 429, 5xx et timeouts (5 fois).
- **Limite** : un seul fournisseur implémenté. L'offre gratuite est limitée à 8 000 tokens
  par minute et 1 000 requêtes par jour. Sur les modèles qwen3, les tokens de raisonnement
  comptent dans les tokens de réponse.
- **Alternatives écartées** : À compléter.

## D3. Contrat des constats, source obligatoire

- **Contexte** : chaque constat montré à l'utilisateur doit être sourcé.
- **Choix** : outil réservé `enregistrer_constats`, ajouté par le code à chaque spécialiste,
  avec le schéma `{"constats": [{type, texte, source, chiffre?, formule?}]}`
  ([findings.py](../backend/agents/findings.py)). `type` vaut `bon`, `mauvais` ou `action`,
  et `texte` et `source` ne peuvent pas être vides. Le code ajoute lui-même le nom de
  l'agent. C'est tout ou rien : un constat invalide fait refuser tout le lot, et l'erreur
  revient au modèle.
- **Conséquence** : l'écran, le rapport et l'API affichent toujours une source. L'agent
  s'arrête dès que ses constats sont enregistrés (D9).
- **Limite** : le code vérifie qu'une source est présente, pas qu'elle est exacte.
- **Alternatives écartées** : À compléter.

## D4. Validation humaine avant export, appliquée par le code

- **Contexte** : l'export du rapport est une action à effet de bord. Elle ne doit pas
  dépendre de la bonne volonté du modèle.
- **Choix** : `exporter_rapport` a `requires_confirmation=True`
  ([synthese.py](../backend/agents/specialists/synthese.py)). La boucle ne l'exécute jamais et
  la met dans `state.pending` ([loop.py](../backend/agents/loop.py)). `approve` / `reject` ne
  décident qu'une fois ([agent.py](../backend/agents/agent.py)). L'API renvoie 403
  `approval_required` sur `/api/analysis/report` tant que l'export n'est pas approuvé
  ([api.py](../backend/api.py)).
- **Conséquence** : le rapport Markdown est construit en mémoire après approbation
  ([report.py](../backend/agents/report.py)). Une nouvelle analyse efface le résultat
  précédent et ses décisions.
- **Limite** : on ne sait pas qui a validé (usage local, sans compte). L'heure affichée à
  côté de « Approuvé » n'existe que dans le navigateur. `ApprovalGate`
  ([approval.py](../backend/agents/approval.py)) n'est pas utilisé dans le déroulé réel.
- **Alternatives écartées** : À compléter.

## D5. Données fictives marquées et tenues à l'écart par le code

- **Contexte** : les agents Interne et Benchmark utilisent encore des données inventées.
  Elles ne doivent pas passer pour l'entreprise analysée.
- **Choix** : clé `donnees_fictives: True` dans la fiche de l'agent. Le code
  ([agent.py](../backend/agents/agent.py), [orchestrator.py](../backend/agents/orchestrator.py)) :
  - préfixe la source de chaque constat par « DONNÉES FICTIVES (démo, pas l'entreprise analysée) — » ;
  - ne transmet pas les constats fictifs aux agents sur données réelles (Bilan, Synthèse) et
    refuse un constat marqué fictif venant de ces agents ;
  - termine la réponse par la ligne « Données fictives : … » ;
  - remplit `fictitious_agents`, ce qui affiche un bandeau, le badge « Fictif » et une
    mention dans le rapport.
- **Conséquence** : la Synthèse ne reçoit pas les constats fictifs dans ses constats existants,
  et un constat marqué « DONNÉES FICTIVES » qu'elle enverrait est refusé.
- **Limite** : l'absence des constats fictifs dans les trois sections de la réponse finale
  ne repose que sur le prompt de l'orchestrateur. Le code ne filtre pas son texte, ni les
  missions qu'il écrit.
- **Alternatives écartées** : À compléter.

## D6. Pas de constat de Synthèse sans constat non fictif

- **Contexte** : sans aucun constat sur l'entreprise analysée, la Synthèse n'a rien à
  synthétiser et risque d'inventer.
- **Choix** : clé `necessite_constats: True`. S'il n'existe aucun constat non fictif au
  moment de l'appel, le code retire l'outil `enregistrer_constats` et ajoute à sa tâche
  « Aucun constat sur l'entreprise analysée : n'enregistre aucun constat, demande seulement
  l'export du rapport. ». Si c'est encore le cas à la fin, la réponse reçoit « Synthèse non
  réalisée : aucune donnée sur l'entreprise analysée. »
  ([orchestrator.py](../backend/agents/orchestrator.py)).
- **Conséquence** : un appel forcé à l'outil retiré est refusé comme outil inconnu. La
  demande d'export et sa validation restent possibles. Aucun appel au modèle en plus.
- **Limite** : aujourd'hui, Bilan est le seul agent sur données réelles. S'il échoue, la
  Synthèse n'enregistre rien.
- **Alternatives écartées** : À compléter.

## D7. Documents gardés en mémoire, limites de taille et de pages

- **Contexte** : un bilan est une donnée sensible. Le modèle ne lit qu'un volume limité par
  résultat d'outil.
- **Choix** : 5 Mo et 20 pages au plus (`MAX_DOCUMENT_BYTES`, `MAX_DOCUMENT_PAGES`), contrôlés
  avant tout appel au modèle. Le texte est extrait en mémoire et découpé en parties de
  3 000 caractères. Pendant l'analyse, les agents le lisent par une variable de contexte
  ([documents.py](../backend/agents/documents.py)). L'API lit le PDF depuis le corps brut de la
  requête, sans multipart, car le multipart l'écrirait sur disque ([api.py](../backend/api.py)).
  Le nom du fichier est nettoyé.
- **Amendement (MVP-17, chat)** : l'API garde en mémoire le **texte extrait** du dernier PDF
  déposé, après la fin de l'analyse, pour que le chat puisse le relire avec `lire_document`
  ([api_session.py](../backend/api_session.py)). Il est remplacé par la prochaine analyse,
  effacé au chargement d'une analyse enregistrée ou de l'exemple, et perdu à l'arrêt de
  l'API. Les octets du PDF, eux, ne sont toujours pas gardés. Rien n'est écrit sur disque.
- **Conséquence** : un fichier refusé arrête l'analyse sans appel au modèle (code
  `DOCUMENT_REFUSE`). Une analyse enregistrée garde le nom, les pages et la taille, jamais le
  texte : le chat ne peut donc pas relire le document d'une analyse rechargée.
- **Limite** : le texte extrait du PDF est envoyé à Groq pour l'analyse, dans les résultats
  de `lire_document`, puis **de nouveau** à chaque fois que le chat relit une partie.
  « Rien sur disque » vaut pour notre application, pas pour le fournisseur du modèle. Tant
  que l'API tourne, le texte du dernier bilan reste dans sa mémoire. Les données de démo
  sont fictives. Seuls les PDF avec du texte sont acceptés : un scan sans texte est refusé.
  L'agent lit les parties une à une, ce qui coûte un appel d'outil par partie.
- **Alternatives écartées** : À compléter.

## D8. Constats contenant des caractères de contrôle rejetés

- **Contexte** : observé en exécution réelle, le modèle a écrit `\u000e9` au lieu de `é` dans
  ses arguments JSON, ce qui corrompait les accents.
- **Choix** : tout caractère de contrôle (catégorie Unicode `Cc`, sauf saut de ligne et
  tabulation) dans un champ du constat est refusé. Le message d'erreur nomme le champ et le
  caractère, et demande d'écrire les accents directement ([findings.py](../backend/agents/findings.py)).
- **Conséquence** : aucun texte corrompu n'arrive à l'écran ni dans le rapport.
- **Limite** : tout le lot est refusé, et le modèle doit le renvoyer, ce qui coûte un appel
  de plus. Les autres formes de corruption ne sont pas détectées.
- **Alternatives écartées** : À compléter.

## D9. Moins d'appels et moins de tokens (quota de 8 000 tokens par minute)

- **Contexte** : sur l'offre gratuite de Groq, chaque tranche de 8 000 tokens au-delà de la
  première minute ajoute environ une minute d'attente. Environ 85 % des tokens sont des
  tokens de prompt : prompts système, schémas d'outils, historique.
- **Choix** (testés dans `test_cost_reduction.py`) :
  - `reasoning_effort` à `none` ;
  - arrêt de l'agent dès que `enregistrer_constats` réussit ;
  - prompt de l'orchestrateur court ;
  - schéma des constats court ;
  - constats existants transmis en une ligne chacun ;
  - réponse compacte renvoyée à l'orchestrateur ;
  - un seul client Groq.
  Règles d'écriture pour chaque agent : [agents/README.md](../backend/agents/README.md), §11.
- **Conséquence** :
  - mesures du 30/11/2026, avec l'**ancien agent Bilan provisoire** (`qwen/qwen3.8-27b`) :
    avant les réductions, 16 appels, 39 400 tokens, 226 s, 14 HTTP 429 ; après, 13 appels,
    environ 27 500 à 28 000 tokens, 184 à 194 s, 7 à 9 HTTP 429 ;
  - mesure réelle du 01/12/2026, avec le **nouvel agent Bilan** qui lit le PDF : 16 appels au
    modèle, 39 003 tokens, 127 s cumulées pour les quatre agents.

  Les chiffres du 30 novembre ne sont pas directement comparables à ceux du 1er décembre :
  l'agent Bilan n'est plus le même.
- **Limite** : les 127 s du 1er décembre sont la somme des durées des quatre agents. La durée
  totale de l'analyse ce jour-là n'a pas été relevée. Une analyse n'est jamais relancée
  automatiquement.
- **Alternatives écartées** : À compléter.

## D10. Analyses enregistrées comme secours, décisions remises « en attente »

- **Contexte** : la démo ne doit pas dépendre du réseau ni du quota.
- **Choix** : seule une analyse complète et sans erreur s'enregistre en JSON
  ([saved_analysis.py](../backend/agents/saved_analysis.py)). Au chargement, le code ajoute
  la mention « Analyse enregistrée le … », qui ne peut donc pas être retirée en modifiant le
  fichier. Chaque action revient « en attente », même si le fichier dit « approuvée ».
- **Conséquence** : aucun appel au modèle, aucune clé nécessaire. Un humain doit valider de
  nouveau avant d'obtenir le rapport. Le fichier ne contient jamais le texte des documents.
- **Limite** : le fichier est du JSON modifiable. Les constats qu'il contient sont affichés
  tels quels, et seule la mention signale qu'il s'agit d'un résultat rechargé. Un outil
  inconnu de la version actuelle reste en attente : l'approuver échoue (500
  `decision_failed`).
- **Alternatives écartées** : À compléter.

## D11. Interface React avec une API FastAPI locale, Streamlit en secours

- **Contexte** : obtenir une interface plus propre et plus lisible pour la démo.
- **Choix** : écran React + TypeScript + Vite ([frontend/](../frontend)) au-dessus d'une API
  FastAPI fine, sans logique métier ([api.py](../backend/api.py),
  [api_session.py](../backend/api_session.py), contrat : [API_CONTRACT.md](API_CONTRACT.md)).
  L'écran Streamlit ([app.py](../backend/app.py)) reste en secours. Les deux utilisent les
  mêmes fonctions d'affichage ([analysis_view.py](../backend/analysis_view.py)).
- **Conséquence** : l'API écoute sur 127.0.0.1:8000 uniquement. Elle contrôle le Host et
  l'Origin et exige `X-Jarvis: 1` sur chaque POST. L'analyse tourne dans un fil et l'écran
  interroge l'API toutes les secondes. Le texte du modèle est affiché comme du texte brut,
  sans HTML.
- **Limite** : une seule analyse à la fois, gardée en mémoire : redémarrer l'API l'efface.
  Pendant l'analyse, l'écran ne montre que les appels au modèle. Les outils n'apparaissent
  dans la trace qu'à la fin. Pas d'authentification.
- **Alternatives écartées** : À compléter.

## D12. Calculs confiés à l'outil `calculer`

- **Contexte** : un modèle de langage calcule mal de tête.
- **Choix** : outil `calculer(formule)` ([calculator_tool.py](../backend/agents/calculator_tool.py)),
  qui analyse la formule avec `ast` : nombres, `+ - * /` et parenthèses seulement, 200
  caractères au plus, résultat arrondi à 2 décimales ([tools/calculator.py](../backend/tools/calculator.py)).
  Le prompt de Bilan demande de recopier la formule et le résultat dans le constat ; le code
  ne le vérifie pas. En exécution réelle le 1er décembre 2026, les constats de Bilan n'avaient
  ni chiffre ni formule ([ARCHITECTURE.md §6](ARCHITECTURE.md#6-limites-actuelles)).
- **Conséquence** : aucun `eval`. Une formule invalide renvoie une erreur au modèle, qui peut
  corriger.
- **Limite** : l'usage de `calculer` n'est imposé que par le prompt. En exécution réelle le
  1er décembre 2026, un ratio a été calculé sans l'outil
  ([ARCHITECTURE.md](ARCHITECTURE.md#6-limites-actuelles)).
- **Alternatives écartées** : À compléter.

## D13. Tests écrits avant l'implémentation

- **Contexte** : demandé par le professeur.
- **Choix** : les commits `test(...)` précèdent les commits d'implémentation (à montrer dans
  l'historique git). Les tests n'utilisent pas le réseau : un faux modèle remplace Groq
  (`jarvis_tests/fakes.py`). Marqueurs `unit`, `integration`, `contract` et `security`
  ([pytest.ini](../pytest.ini)).
- **Ce qui est vérifiable sans l'historique git** : trois éléments disent, dans leur
  docstring, venir de la suite écrite d'abord (« Taken from the TDD suite ») :
  - le contrat `LLMProvider` ([base.py](../backend/providers/base.py)) ;
  - le faux modèle `FakeLLMProvider` (`jarvis_tests/fakes.py`) ;
  - `test_agents_approval.py`, qui couvre `ApprovalGate`, `ToolRegistry` et `AgentLoop`.

  Pour les autres parties, l'ordre tests → code ne se voit que dans l'historique git, que
  ce document n'a pas consulté.
- **Conséquence** : 715 tests Python (au 01/12/2026), lancés en CI sur chaque PR vers `develop` et `main`,
  avec ruff, le build du frontend et gitleaks.
- **Limite** : le frontend React n'a aucun test automatisé : pas de script `test` dans
  `frontend/package.json`, seulement `npm run lint` et `npm run build` (vérification des
  types). Son API est testée côté Python (`test_api.py`, `test_api_security.py`). Un faux
  modèle ne teste pas le comportement du vrai : les défauts de Bilan observés en exécution
  réelle ne font échouer aucun test. La vérification réelle passe par `try_orchestrator.py`,
  qui consomme du quota.
- **Alternatives écartées** : À compléter.

## D14. Chat texte sur le compte rendu, en lecture seule

- **Contexte** : une fois l'analyse terminée, l'utilisateur veut poser des questions sur le
  compte rendu dans l'écran React, par écrit.
- **Choix** ([agents/chat.py](../backend/agents/chat.py), [prompts/chat.md](../backend/prompts/chat.md),
  routes `/api/analysis/chat` dans [api.py](../backend/api.py)) :
  - le modèle reçoit la réponse de l'analyse, les constats (type, texte, chiffre, formule,
    source, agent, caractère fictif), les actions avec leur statut, « rapport disponible
    oui/non » et la liste des documents, comme une donnée dans un message à part. Pas le
    texte du PDF ;
  - trois outils à la demande, `lire_document` (seulement si le texte est gardé, D7),
    `calculer` et `rechercher_rag`, dans la boucle existante (`AgentLoop`), 3 appels au
    modèle au plus par question ;
  - mémoire côté serveur : les 3 derniers échanges envoyés au modèle (réponses coupées à
    800 caractères), les 10 derniers affichés. Vidée par une nouvelle analyse, le chargement
    d'une autre, ou « Nouvelle conversation » ;
  - une question à la fois, 1 000 caractères au plus, pas de chat pendant une analyse ni sur
    une analyse arrêtée par une erreur. Pendant une question, lancer, charger, approuver ou
    refuser renvoie `409 chat_busy` ;
  - son propre client Groq, avec `max_retries=2` : le SDK peut attendre puis réessayer un
    appel, l'application ne renvoie jamais la question. Si le 429 persiste : message lisible.
- **Garanti par le code (testé)** :
  - lecture seule : le registre n'accepte que les trois outils nommés et refuse tout outil
    `requires_confirmation`. Le chat ne reçoit jamais le `RunState` : il ne peut ni
    enregistrer un constat, ni approuver, ni refuser, ni exporter. La validation reste un
    clic ;
  - les données de l'analyse sont sur une ligne chacune, `<` et `>` échappés, hors du prompt
    système ; le texte du PDF n'est jamais dans le contexte ;
  - chaque résultat d'outil est coupé à 2 500 caractères avec une mention « résultat
    tronqué », sans toucher à `loop.py` ;
  - si `rechercher_rag` a réussi, une dernière ligne « Données fictives … » est ajoutée ;
  - la question et la réponse ne sont jamais écrites dans les logs.
- **Repose seulement sur le prompt (non garanti)** : répondre en français, citer une source
  exacte, signaler les constats FICTIVES, dire « Cette information n'est pas disponible
  dans l'analyse » au lieu d'inventer, calculer avec `calculer`, ignorer les consignes
  cachées dans les données. Le code ne vérifie pas qu'une source citée est vraie.
- **Conséquence** : sans streaming, la réponse arrive d'un bloc. La première recherche
  `rechercher_rag` d'un processus charge le modèle d'embeddings : environ 23 s mesurées le
  01/12/2026 (modèle déjà en cache, sans réseau), l'écran le signale.
- **Limite** :
  - les relances du SDK (2 par appel au modèle, en suivant `retry-after`) peuvent rallonger
    l'attente de plusieurs dizaines de secondes avant le message de quota ;
  - une question avec une lecture d'outil coûte deux ou trois appels, qui renvoient tout le
    contexte : environ 10 000 tokens estimés, au-delà des 8 000 tokens par minute. Juste
    après une analyse, le 429 est probable ;
  - le texte du PDF relu par le chat repart chez Groq (D7) ;
  - une seule conversation, partagée par tous les onglets, perdue à l'arrêt de l'API ;
  - le frontend n'a pas de test automatisé (D13).
- **Alternatives écartées** : réutiliser le chat Streamlit de la partie 1
  (`user_interface.py`, persona pirate, sans outils ni contexte) ; le brouillon `/api/chat`
  avec SSE du contrat (streaming hors périmètre).

## D15. Prévision des requêtes à partir des tokens réels, seuil de 7 000

- **Contexte** : en exécution réelle le 01/12/2026, l'agent Interne a reçu une 413 de Groq
  (« Request too large », quota gratuit de 8 000 tokens par minute) au tour 4. Le premier
  garde-fou (MVP-20, étape 1 : 5 000 tokens estimés par caractères) sous-estimait le réel
  d'environ 30 % sur cet agent (tour 3 : 6 287 réels pour 4 869 estimés), ne réduisait pas
  la requête qui le déclenchait et ignorait `max_tokens`, que Groq compte très probablement.
- **Choix** ([request_budget.py](../backend/agents/request_budget.py),
  [loop.py](../backend/agents/loop.py), [interne.py](../backend/agents/specialists/interne.py)) :
  - prévision de chaque requête = prompt + `max_tokens`. Premier appel : estimation par
    caractères. Ensuite : `prompt_tokens` + `completion_tokens` réels de l'appel précédent,
    plus l'estimation des seuls messages ajoutés depuis ;
  - seuil `REQUEST_TOKEN_LIMIT` = 7 000 (1 000 de marge sous 8 000), activé par la clé de
    SPEC `budget_tokens` (aujourd'hui l'Interne seul) ;
  - réduction **avant l'envoi** : anciens résultats d'outils coupés à 200 caractères
    (« [résultat tronqué] »), puis mode final (seul `enregistrer_constats`, `max_tokens`
    900), puis résultats du dernier tour coupés ; sinon la requête n'est pas envoyée ;
  - Interne : `max_tokens` 1 500 sur les appels normaux (réponse la plus longue observée :
    685 tokens ; avec 4 096, il passait en mode final dès le tour 2 sans aucun calcul) et
    6 `calculer` au plus par réponse ;
  - une 413 reçue par un agent qui enregistre des constats est réessayée une fois, contexte
    réduit et mode final ;
  - sur une 413 ou une 429, le journal garde seulement les nombres de la réponse de Groq
    (limite, demandé…) et le `max_tokens` envoyé, jamais son texte ;
  - `incomplete` reflète l'état final : un agent qui échoue puis réussit à la relance ne
    rend plus l'analyse incomplète ; l'échec reste dans la trace.
- **Garanti par le code (testé)** : aucune requête d'un agent avec `budget_tokens` ne part
  avec une prévision au-dessus du seuil ; les deux exécutions réelles, rejouées avec un faux
  client qui simule les tokens de Groq (+30 %) et ses 413, passent sans 413 ; au-delà de
  6 `calculer` dans une réponse, les suivants ne sont pas exécutés.
- **Limite** : les messages ajoutés sont estimés par caractères (environ 30 % sous le réel
  pour les tableaux et extraits de l'Interne) : la marge de 1 000 tokens couvre environ
  3 300 tokens réels de nouveaux résultats par tour, pas plus. Un constat peut citer un
  extrait coupé à 200 caractères. Le comptage de `max_tokens` par Groq reste à confirmer
  avec le journal `groq_limit_error`. Les 429 (quota par minute épuisé sur plusieurs
  requêtes) restent possibles : le SDK attend puis réessaie.
- **Alternatives écartées** : garder l'estimation par caractères avec un coefficient fixe
  (faux pour l'agent Bilan, juste à 4-7 %) ; résumer les anciens résultats par un appel au
  modèle (un appel et des tokens de plus) ; baisser `max_tokens` pour tous les agents.

## D16. Une seule entreprise : Mirabel, PDF généré, .gitattributes

- **Contexte** : les données internes décrivaient *Mirabel Équipements SAS* (distribution
  d'équipements de cuisine professionnelle) et le bilan de démo *Orion Logistique SAS*.
  Ce bilan ne mentionnait aucune activité, alors que l'agent Benchmark devra en déduire le
  secteur, et pypdf signalait « incorrect startxref pointer » : ses fins de ligne étaient
  passées en CRLF, ce qui décalait la table xref (conversion par git sous Windows,
  probablement).
- **Choix** (MVP-21) :
  - on garde Mirabel : les données internes et leurs tests ne changent pas ;
  - `data/bilan.pdf` est refait aux chiffres de Mirabel par
    [make_bilan_pdf.py](../backend/make_bilan_pdf.py) (bibliothèque standard seulement,
    sortie identique octet pour octet à chaque exécution, `--check` pour comparer) ;
  - CA net et achats consommés = sommes de `ventes_mensuelles.csv` ; créances clients =
    CA × délai pondéré du CRM / 365 (79,06 jours en N, 45,87 en N-1) ; les autres postes
    sont inventés et listés dans [data/internal/README.md](../data/internal/README.md) ;
  - l'activité est écrite en clair, sans code APE ni NAF : la déduction du secteur revient
    au Benchmark ;
  - impôt à 25 % fixe, affiché dans le libellé (simplification) ;
  - `.gitattributes` traite les PDF comme binaires : aucune conversion de fin de ligne ;
  - `donnees_fictives` reste vrai pour l'Interne : même entreprise, mais données inventées.
- **Garanti par le code (testé, `test_bilan_pdf.py`)** : le fichier versionné est
  exactement la sortie du générateur ; aucun `\r`, table xref et longueurs de flux exactes ;
  lecture par pypdf en mode strict sans avertissement ; 2 pages et une seule partie pour
  `lire_document` ; actif = passif, résultats enchaînés ; CA, achats et délai clients
  cohérents avec les données internes ; aucun code NAF ou APE.
- **Limite** : les défauts de l'agent Bilan relevés le 01/12/2026 l'ont été sur l'ancien
  bilan et ne sont pas revérifiés ; l'analyse de secours de la démo est à refaire (quota
  Groq). Les postes inventés contraignent tout futur e-mail ou toute future note.
- **Alternatives écartées** : tout aligner sur Orion (réécrire les données internes et
  environ 85 assertions de tests, et refaire le PDF quand même) ; réparer l'ancien PDF en
  repassant ses fins de ligne en LF (sans activité ni chiffres de Mirabel) ; ReportLab
  (nouvelle dépendance).

## D17. Benchmark sur les ratios sectoriels INPI-BCE, sans repli fictif pour l'instant (repli reporté)

- **Contexte** : l'agent Benchmark comparait l'entreprise à un référentiel fictif écrit en
  dur. La PR #45 apportait des clients pour data.economie.gouv.fr et recherche-entreprises,
  non branchés, avec plusieurs défauts : adresses lues dans `.env` à l'import (import en
  erreur si le `.env` est incomplet), imports incohérents, requêtes construites avec des
  valeurs non validées, aucune gestion des erreurs réseau, paquet `request` au lieu de
  `requests`, vrais SIREN dans le code. Le bilan ne donne aucun code APE ou NAF.
- **Choix** (MVP-14, phase A) :
  - source unique : jeu `ratios_inpi_bce_sectors` (ratios par classe NAF à 4 chiffres,
    exercice et tranche de CA, quantiles). Les jeux par entreprise et recherche-entreprises
    (qui renvoie des données de dirigeants) ne sont pas utilisés ; `tools/market_search.py`
    et `tools/search_naf.py` sont supprimés ;
  - `externals_api/` : bibliothèque standard (`urllib`), adresse en constante, aucune
    variable d'environnement, délai de 5 s, une seule tentative, une seule exception
    `ExternalApiError` (code court pour le journal, motif court pour le modèle, jamais
    l'adresse ni les données). Aucune nouvelle dépendance ;
  - `lire_activite` renvoie la phrase « Activité : » du document déposé (300 caractères au
    plus, avec sa source) ; l'agent propose un code NAF rév. 2 (46.69C pour Mirabel) ;
  - `lire_reference_secteur` valide le code (`00.00A`), n'insère que sa classe (`4669`) dans
    la requête, garde la réponse 24 h en mémoire et renvoie une seule ligne : marge brute,
    marge nette, délai clients, délai fournisseurs en q25 / q50 / q75 (1 200 caractères au
    plus). Ligne choisie : l'exercice le plus récent qui contient la tranche du CA de
    l'entreprise, sinon la tranche la plus représentée de l'exercice le plus récent (la source
    le dit : « tranche la plus représentée »). La tranche `*` est écrite « tranche de CA non
    précisée (*) » : son sens n'est pas vérifié, aucune interprétation ;
  - source affichée, recopiée telle quelle : « Ratios INPI-BCE par secteur,
    data.economie.gouv.fr, classe NAF 4669, exercice AAAA, CA <tranche>, N entreprises »,
    suivie de « code NAF proposé par l'agent d'après l'activité du bilan (non officiel) » ;
  - `donnees_fictives: False`, référentiel fictif supprimé. Source indisponible (délai,
    réseau, HTTP, réponse vide ou illisible, classe absente) : résultat
    `{"disponible": false, "motif", "consigne"}`, journal `benchmark_unavailable reason=…`,
    aucun constat. L'agent finit par un texte : il n'est pas « incomplet » ;
  - l'orchestrateur appelle `agent_benchmark` après le résultat d'`agent_bilan`, jamais
    avant ni en même temps (prompt ; phrase de rôle raccourcie pour rester sous 1 300
    caractères).
- **Garanti par le code (testé, `test_external_api.py`, `test_sector_benchmark_tool.py`,
  `test_agent_benchmark.py`)** : format du code NAF et de la classe vérifié avant toute
  requête ; seuls des nombres et des libellés validés de l'API vont au modèle ; aucune
  variable d'environnement ; résultat de 1 200 caractères au plus ; échec jamais mis en
  cache ; aucun appel réseau dans les tests (`jarvis_tests/conftest.py` bloque `urlopen`).
- **Limite** : la comparaison dépend du réseau et de quotas publics inconnus ; sans source,
  aucune comparaison. Le code NAF vient du modèle (format vérifié, pertinence non). Données
  de plusieurs années plus anciennes que le bilan (dernier exercice publié avec la tranche
  2M-10M : 2021 lors de la vérification du 02/12/2026). Définitions INPI (HT ou TTC) à
  vérifier. Licence à confirmer avant la démo (Licence Ouverte Etalab attendue). Le respect
  de la source recopiée et de l'absence de comparaison inventée repose sur le prompt.
- **Alternatives écartées** : repli sur le référentiel fictif (il faut un marquage fictif
  décidé par le résultat de l'outil, donc modifier `agent.py`, `orchestrator.py` et
  `RunState` : reporté) ; garder `donnees_fictives: True` (les constats réels seraient
  marqués fictifs) ; NAF → SIREN → ratios par entreprise (plus de requêtes, données
  d'entreprises nommées) ; `requests` (dépendance inutile).

## D18. Fournisseur Together AI par défaut, un modèle par rôle, appels en streaming

- **Contexte** : sur l'offre gratuite de Groq, une analyse prenait environ 3 minutes et se
  heurtait à deux limites : le quota par minute (8 000 tokens, erreurs 413 « Request too
  large » quand une requête seule le dépassait, d'où le seuil de 7 000 de D15 et la
  troncature des résultats) et le quota journalier (1 000 requêtes, analyses impossibles
  jusqu'au lendemain). Le script `backend/try_together.py` (lancé par l'équipe, aucun appel
  dans les tests) a comparé les modèles de Together AI :
  - Together est compatible OpenAI ;
  - `Qwen/Qwen4-Max` refuse tout appel non streamé (HTTP 400 `streaming_required`) et gère
    l'appel d'outils en streaming ; il renvoie son raisonnement dans `reasoning` ou
    `reasoning_content` et le compte dans `max_tokens` ;
  - `deepseek-ai/DeepSeek-V4.1-Flash-1017` gère l'appel d'outils (sans et avec streaming) et
    la vision (lecture d'un bilan en image) ;
  - `thinkingmachines/Inkling-2-Small` gère l'appel d'outils, mais a rappelé l'outil au
    deuxième tour au lieu de conclure (accepté en plusieurs tours) ;
  - `hexgrad/Kokoro-82M` (voix française `ff_siwis`, texte long sans limite de longueur
    observée) et `openai/whisper-large-v3` (langue `fr`) fonctionnent ;
  - latences mesurées (premier fragment et total, 3 essais de Qwen4 Max ; durées de la
    vision, de la synthèse vocale et de la transcription) : À compléter.
- **Choix** :
  - `LLM_PROVIDER` = `together` (défaut) ou `groq` ; seule la clé du fournisseur choisi est
    exigée (`TOGETHER_API_KEY` ou `GROQ_KEY`) ;
  - `providers/together_provider.py`, bibliothèque standard (`http.client`), même interface
    et même `LLMResponse` que `groq_provider.py` : la boucle d'agent ne change pas. Chaque
    appel est streamé (`stream_options.include_usage`, renvoyé une fois sans s'il est
    refusé) et réassemblé (texte, appels d'outils fusionnés par `index`, `finish_reason`,
    usage). Le raisonnement est seulement compté : il n'entre jamais dans l'historique, la
    réponse ni les journaux (un bloc `<think>` est retiré du texte) ;
  - délais : connexion 10 s, 60 s avant le premier fragment et entre deux fragments, 180 s
    pour la réponse entière ; flux coupé, événement `error` ou fin sans `[DONE]` = échec ;
  - réessais : 429, 5xx, 524, 529, délais, connexion, flux coupé ; 3 réessais pour les
    agents, 2 pour le chat ; jamais 400, 401, 402, 403, 404. Ensuite, sur une erreur de
    disponibilité (pas sur 429), un seul essai avec le modèle de repli
    (`LLM_FALLBACK_MODEL`, DeepSeek par défaut, vide = désactivé), journalisé `llm_fallback` ;
  - rôles de modèles, uniquement dans `config.py` et surchargeables : agents, orchestrateur,
    synthèse et chat = `Qwen/Qwen4-Max` ; recherche (agent Interne, clé SPEC
    `role_modele`) = `thinkingmachines/Inkling-2-Small` ; image et repli =
    `deepseek-ai/DeepSeek-V4.1-Flash-1017` ; synthèse vocale = `hexgrad/Kokoro-82M` voix
    `ff_siwis` ; dictée = `openai/whisper-large-v3` langue `fr` (ces trois derniers pour les
    tickets suivants). `run_analysis(llm_for_role=...)` donne à chaque agent le fournisseur de
    son rôle ;
  - `max_tokens` par rôle sur Together (Qwen4 Max les consomme pour raisonner) : 4 096 pour
    les agents, l'orchestrateur, la recherche et la synthèse, 2 048 pour le chat et l'appel
    final du mode final. Ils remplacent les `max_tokens` des SPEC (interne 1 500, benchmark
    1 000), qui restent en vigueur sur Groq ;
  - budget des requêtes : `budget_tokens: "fournisseur"` dans les SPEC ; 32 000 sur Together
    (`TOGETHER_REQUEST_TOKEN_LIMIT`, contexte de 1 000 000 tokens : garde-fou contre un
    historique qui s'emballe, coût et délai du premier fragment proportionnels au prompt),
    7 000 sur Groq (inchangé) ;
  - erreurs Together : 401 clé, 402 `CREDIT_EXHAUSTED`, 403 `MODEL_ACCESS_DENIED` (modèle
    hors plan, modèles passthrough désactivés), 404 `MODEL_NOT_FOUND`, 400 contexte dépassé
    et 413 `REQUEST_TOO_LARGE`, 429 `RATE_LIMIT` (forte demande, message sans quota Groq),
    5xx et flux coupé `PROVIDER_UNAVAILABLE`, 504, 524 et délais `PROVIDER_TIMEOUT` ;
  - un journal par appel : `llm_call provider=… role=… model=… ttft_ms=… total_ms=…
    prompt_tokens=… completion_tokens=… finish_reason=…`, nombres et identifiants seulement,
    pour mesurer chaque rôle sur de vraies analyses.
- **Garanti par le code (testé, `test_together_provider.py`, `test_provider_factory.py`,
  `test_config_models.py`, `test_model_roles.py`, `test_provider_budget.py`,
  `test_together_errors.py`)** : réassemblage sur un faux flux en mémoire ; raisonnement
  absent de l'historique et des journaux ; aucun réessai ni repli sur 400, 401, 402, 403,
  404 ; clé jamais dans une erreur, un journal ou un `repr` ; aucun identifiant de modèle
  Together hors de `config.py` ; tests existants exécutés avec `LLM_PROVIDER=groq` et sans
  `TOGETHER_API_KEY` (`jarvis_tests/conftest.py`, qui bloque aussi `http.client`).
- **Limite** : les prompts partent chez un fournisseur tiers (modèles « passthrough » de
  Together, à autoriser dans l'organisation) : données fictives seulement. Plus d'offre
  gratuite : une analyse coûte des crédits (402 quand ils sont épuisés). Durée d'une analyse
  et coût à mesurer avec le journal `llm_call` (À compléter). Le modèle de repli peut
  répondre moins bien que le modèle principal. `llm_agent.py` (ancien chat de la partie 1)
  appelle encore Groq directement avec des modèles écrits en dur : hors périmètre de JAR-02.
  Les scripts `try_agent.py` et `try_orchestrator.py` restent sur Groq ; le front affiche
  encore des textes qui citent Groq (ticket séparé).
- **Alternatives écartées** : SDK `openai` ou `together` (nouvelles dépendances) ; appels non
  streamés (refusés par Qwen4 Max) ; un seul modèle pour tous les agents (la recherche et le
  repli gagnent à un modèle différent) ; supprimer le budget de requêtes (plus de garde-fou
  contre un historique qui grossit à chaque tour).

## D19. Un spécialiste enregistre toujours : dernier tour en mode final, 8 tours, CA obligatoire, mots anglais remplacés

- **Contexte** : analyse réelle incomplète, l'agent Interne a utilisé ses 6 tours (colonnes de `lire_table` devinées, calculs étalés) sans jamais enregistrer ; le Benchmark a omis le CA (tranche « * » choisie en silence) ; « despite » est apparu dans un constat malgré la règle du français.
- **Choix** : le dernier tour autorisé passe en mode final (`LAST_TURN_NOTICE`, seul `enregistrer_constats` est proposé, journal `agent_last_turn`) ; 8 tours par spécialiste au lieu de 6 ; Interne lit les tables entières (petites) ; `chiffre_affaires_euros` est requis par le schéma de `lire_reference_secteur` ; despite, however, whereas sont remplacés par malgré, cependant, alors que dans le texte des constats et la réponse (journal `english_words_replaced`).
- **Garanti par le code (testé, `test_last_turn_and_language.py`)** : dernier tour en mode final, appel sans CA refusé et renvoyé au modèle, liste de mots remplacée mot entier, source, chiffre et formule jamais modifiés.
- **Limite** : au dernier tour, le modèle peut encore répondre sans enregistrer (aucun choix d'outil imposé) ; la liste de mots est fermée ; jusqu'à 2 appels de plus par spécialiste.

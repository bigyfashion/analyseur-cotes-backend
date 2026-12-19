# Limites de debit par operation (26.4.0)

| Operation | Limite | Cle | Stockage |
|---|---|---|---|
| Toute l'API | 300 requetes / 15 min | adresse IP | memoire |
| Connexion | 10 / 15 min | IP | Postgres |
| Connexion (echecs seulement) | 20 / 15 min | compte (empreinte du courriel) | Postgres |
| Inscription | 10 / heure | IP | Postgres |
| Renouvellement de session | 60 / 15 min | IP | memoire |
| Demande de recuperation de compte | 5 / 15 min par IP et 3 / heure par courriel | IP, courriel | Postgres |
| Utilisation d'un lien de recuperation | 10 / 15 min | IP | Postgres |
| Double authentification (verification) | 10 / 15 min par IP et 5 echecs / 15 min par compte | IP, compte (jeton signe) | Postgres |
| Changement de mot de passe, gestion du 2e facteur | 10 / 15 min | IP | Postgres |
| Reinitialisation par SETUP_TOKEN | 5 / 15 min par IP et 20 / heure global | IP, global | Postgres |
| Changement de role ou suspension (admin) | 30 / 15 min | IP | Postgres |
| Webhooks de paiement | 120 / 15 min | IP | memoire |

Les compteurs en Postgres survivent a un redemarrage et sont partages entre plusieurs instances (verifie par test: 5 echecs sur une instance + 5 sur une
autre declenchent le blocage sur les deux). Si la base est indisponible, le limiteur laisse passer (la requete echouerait de toute facon) et ecrit une alerte.
L'adresse IP vient de `X-Forwarded-For` avec `trust proxy = 1` (un seul relais de confiance): a CONFIRMER sur Render (voir le rapport).

# Procedure de deploiement (serveur 26.5.0, compatible 26.3.2 / 26.4.0)

Principe: sur Render, un `git push` sur `main` deploie tout de suite et applique les migrations au demarrage.
Donc **la sauvegarde verifiee vient AVANT le push**, jamais apres (le chapitre 10 du rapport de phase 2 avait cet ordre inverse).
Rien de ce qui suit ne doit etre fait sans l'autorisation explicite du proprietaire.

## 0. Conditions de depart
- Branche de travail validee en preproduction (voir docs/ENVIRONNEMENTS.md). Jamais directement en production.
- Tests de non-regression verts (`tests/phase3/`), y compris le test de retour arriere.
- Archive du site Netlify actuel conservee (Deploys > deploiement actif).
- Identifiant du dernier deploiement Render sain note (onglet Events).

## 1. Controle obligatoire avant toute publication
```
DATABASE_URL=<base a proteger> ADMIN_DATABASE_URL=<serveur de TEST> ./scripts/preflight-deploiement.sh
```
Il fait: sauvegarde + empreinte, restauration dans une base temporaire avec comparaison table par table, controle de
fraicheur (moins de 15 min), liste des migrations qui vont s'appliquer. Resultat `PRET` (code 0) ou `ARRET` (code 1).

## 2. Conditions d'arret (ne rien publier si l'une est vraie)
- Le controle ci-dessus affiche `ARRET`.
- Une migration a appliquer n'a pas ete testee sur une copie restauree de la production.
- Le serveur de preproduction ne repond pas `ok` sur `/api/v1/ready`.
- Aucune personne n'est disponible pour surveiller les 30 minutes suivant la publication.
- Un compte administrateur avec 2e facteur n'a pas ses codes de secours hors ligne (risque de blocage).

## 3. Publication
1. (Facultatif, recommande si une migration modifie des donnees) `MAINTENANCE_MODE=true` dans Render: le serveur repond 503
   (`maintenance`, Retry-After 300) a tout sauf `GET /api/v1/health`, sans aucun acces a la base. Le site affiche un message.
2. Push de la branche validee vers `main` (autorisation explicite requise).
3. Render deploie. Surveiller Events puis Logs: attendre `Base Postgres initialisee`, `API v1 26.5.0`, aucun avertissement inattendu.
4. Verifier `GET /api/v1/health` (version, etat) et `GET /api/v1/ready` (200).
5. Retirer `MAINTENANCE_MODE`, puis tester: connexion normale, connexion administrateur avec 2e facteur, une page premium.
6. Netlify: deposer le dossier `pwa` du site correspondant, puis `docs/` du site: liste de controle post-deploiement.

## 4. Fin de transition (apres validation, une etape a la fois, chacune avec autorisation)
`EMAIL_VERIFICATION_REQUIRED=true` seulement si SMTP fonctionne; `SETUP_DESACTIVE=true` seulement quand
`node scripts/pret-retrait-setup-token.js` repond PRET; voir docs/AUTHENTIFICATION.md.

## 5. Compatibilite des versions
| Serveur sur la base migree | Site v26.12 | Site v26.13 | Site v26.14 |
|---|---|---|---|
| 26.3.2 (apres preparation du retour arriere) | oui | oui (nouveautes absentes) | oui (nouveautes absentes) |
| 26.4.0 | oui (sauf admin avec 2e facteur) | oui | oui (sans verification courriel) |
| 26.5.0 | oui (inscription: reponse 202 non geree, utiliser v26.14 si la verification est active) | oui | oui |

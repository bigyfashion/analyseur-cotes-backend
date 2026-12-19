# Proposition: acces securise a The Odds API (non implementee, decision a prendre)

## Situation actuelle
Chaque utilisateur colle SA cle The Odds API dans le navigateur (localStorage, cle `cotes20.apikey`). Elle part dans l'adresse
(`?apiKey=...`) vers le relais Netlify `/oddsapi/...`, puis vers The Odds API. Consequences: la cle est lisible par tout script
de la page (d'ou la CSP stricte), par l'historique des journaux Netlify, et un site commercial ne peut pas offrir le service sans
que chaque client ouvre son propre compte fournisseur.

## Option A: cles personnelles (BYOK) via le serveur
Le navigateur envoie la cle dans un en-tete a NOTRE serveur (`POST /api/v1/odds/...`, authentifie, abonnement actif), qui appelle
The Odds API et renvoie le resultat. La cle n'est jamais dans une adresse ni dans un journal. Avantage: cout nul pour la plateforme,
cle jamais stockee (ou stockee chiffree si l'utilisateur l'accepte). Inconvenient: friction (chaque client doit avoir une cle), qualite
de service variable.

## Option B: cle de la plateforme (recommandee pour une vente en SaaS)
La cle vit seulement dans une variable d'environnement du serveur. Le serveur offre `GET /api/v1/odds/sports`, `/odds/:sport` etc.:
- authentification + abonnement actif obligatoires (visiteurs, expires, suspendus: refuses)
- liste blanche stricte des chemins et parametres transmis
- cache partage cote serveur (les cotes sont les memes pour tous: 30 a 60 s de cache divisent la consommation par le nombre d'utilisateurs)
- quota par utilisateur (ex. 200 appels/jour, compteur en base, reponse 429) et plafond global mensuel (coupe-circuit avant epuisement des credits)
- journal de consommation (par utilisateur et par jour) + alerte a 70 % et 90 % du quota fournisseur
- verifier les conditions d'utilisation et de redistribution de The Odds API avant de revendre les donnees (point juridique a valider)
Cout: les credits du forfait fournisseur deviennent une charge d'exploitation; il faut un forfait adapte au nombre d'abonnes.

## Recommandation
Option B pour commercialiser, en gardant l'option A comme mode "avance" facultatif. Les relais Netlify `/oddsapi` disparaissent alors
(le site n'appelle plus que notre serveur), ce qui ferme aussi le relais ouvert restant. A planifier comme un lot distinct (environ 1 a 2 jours de travail + tests de charge).


---
## Mise a jour 26.6.0: option B devenue « scan central »
Le relais decrit ci-dessus partage desormais ses reponses entre tous les utilisateurs, regroupe les appels identiques, impose les parametres de cout, sert les dernieres donnees connues en cas de panne et compte les credits reellement factures. Voir docs/SCAN_CENTRAL.md.

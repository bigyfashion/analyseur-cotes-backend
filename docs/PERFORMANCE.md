# Performance et ressources recommandees

## Mesures (machine de test a 2 coeurs, Node 22, cout bcrypt 12)
| Implementation | Hachage | Connexions simultanees (6) | Reactivite de /health pendant la charge |
|---|---|---|---|
| bcryptjs (defaut) | environ 343 ms | 2,9 par seconde | mediane 475 ms, maximum 744 ms |
| module natif `bcrypt` | environ 275 ms | 6,6 par seconde | mediane 2 ms, maximum 7 ms |
Detail: `tests/phase3/bench_bcrypt.json` et `bench_login.json` (les valeurs varient un peu d'une execution a l'autre). Les hachages sont compatibles dans les deux sens (`$2a$` et `$2b$`).
bcryptjs bloque la boucle d'evenements pendant le calcul: sous charge de connexions, tout le reste du serveur attend.
Option `BCRYPT_IMPL=native` (module a installer, retour automatique a bcryptjs s'il est absent). Le cout 12 n'est jamais abaisse.

## Protocole sur une preproduction representative (a executer avant la mise en vente)
1. Meme offre Render et meme version de Postgres que la production prevue; base avec donnees fictives de volume realiste (QA).
2. Scenarios (outil `k6` ou `autocannon`): (a) 50 utilisateurs qui consultent les pronostics, (b) 20 connexions par minute, (c) 10 inscriptions par minute, (d) relais des cotes avec cache.
3. Mesurer: latence p50/p95/p99 par route, taux d'erreur, CPU et memoire (onglet Metrics de Render), nombre de connexions Postgres, temps de reveil a froid.
4. Criteres de passage proposes: p95 inferieur a 800 ms hors connexion, p95 des connexions inferieur a 2 s, erreurs 5xx inferieures a 0,5 %, aucune saturation du CPU au-dela de 5 minutes.
5. Consigner les resultats dans le rapport avant la decision "commercialisation payante".

## Ressources recommandees
- Phase gratuite (quelques dizaines d'utilisateurs): offre actuelle acceptable, avec les limites d'endormissement. Module natif conseille.
- Commercialisation: service web payant sans endormissement (au moins 1 coeur dedie et 512 Mo; 2 coeurs si plus de 20 connexions par minute), base Postgres avec sauvegardes
  quotidiennes automatiques et restauration a un instant donne, environnement de QA separe. **Ces achats necessitent ton autorisation explicite.**

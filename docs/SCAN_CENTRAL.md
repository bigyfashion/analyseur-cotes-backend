# Scan central: aucune cle, aucun credit, aucun budget cote utilisateur

Version serveur 26.6.0 / site v26.15. Etat: **construit et teste en local, NON active, NON deploye**.
Rien ne change en production tant que le proprietaire n'a pas (1) autorise le deploiement, (2) choisi un forfait
du fournisseur, (3) saisi lui-meme la cle dans Render, (4) active l'interrupteur `ODDS_PROXY_ENABLED=true`.

## Ce que voit l'utilisateur
Il ouvre l'application, se connecte, appuie sur **Scanner les matchs**. Il n'y a plus de champ de cle, de bouton
« Tester », de credits, de budget par jour, ni de choix de bookmakers/marches. Si le fournisseur est momentanement
indisponible, il recoit un message simple (« Scan momentanement indisponible, reessaie dans quelques minutes »)
ou, si des cotes recentes existent deja sur le serveur, ces dernieres cotes connues.

## Comment ca marche
1. L'application demande `GET /api/v1/odds-config` (public, sans donnee sensible). Si `actif=true`, elle passe par le serveur.
2. Chaque requete de cotes va a `GET /api/v1/odds/v4/sports/...` avec le compte connecte (abonnement valide requis, 402 sinon).
3. Le **serveur** ajoute la cle de la plateforme, impose les parametres (10 bookmakers = 1 region, marche `h2h`, cotes decimales)
   et garde la reponse en memoire partagee pour tous les utilisateurs:
   - cotes: 10 minutes (`ODDS_CACHE_SECONDS=600`), liste des matchs: 5 minutes, liste des ligues: 6 heures;
   - des demandes identiques et simultanees sont **regroupees en un seul appel** au fournisseur;
   - si le fournisseur tombe, ou si le plafond mensuel est atteint, les dernieres donnees connues (6 heures au plus) restent servies;
   - sinon: 502/503 `scan_indisponible`, message neutre, jamais l'adresse du fournisseur (qui contient la cle).
4. L'ancien mode (cle personnelle de l'utilisateur) reste le **secours automatique** tant que le scan central n'est pas actif.

## Cout pour la plateforme (independant du nombre d'utilisateurs)
- Un appel de cotes = 1 credit (1 region x 1 marche) par ligue et par rafraichissement; `/sports` et `/events` = 0 credit.
- Maximum theorique, scan continu 24 h/24 sur N ligues: N x 6 par heure x 24 x 30 credits par mois.
  - 5 ligues: 21 600 credits/mois. 12 ligues: 51 840 credits/mois.
- En pratique beaucoup moins: seules les ligues qui ont des matchs declenchent un appel payant, et personne ne scanne en continu.
- Forfaits publics de The Odds API (consultes le 19 dec. 2026): gratuit 500 credits/mois, 20 000 credits = 30 USD/mois,
  100 000 credits = 59 USD/mois. Le gratuit ne suffit pas pour un produit commercial.
- Plafond de securite: `odds_budget_mensuel` (reglable dans le tableau de bord admin, `PUT /admin/api-limits`).
  Au plafond, plus aucun appel payant n'est fait; alertes a 80 % et 100 %. **Le plafond par defaut est 450 credits (gratuit):
  a relever en fonction du forfait choisi.**
- Les credits sont lus dans l'en-tete `x-requests-last` du fournisseur (valeur reellement facturee), pas estimes.

## Reserve contractuelle a lever AVANT la commercialisation
Les conditions de The Odds API (mises a jour le 31 aout 2026) se reservent le droit de revoquer la cle en cas de
« revente ou redistribution de nos donnees comme service de donnees ». Afficher des cotes a des abonnes dans une application
d'analyse n'est pas, a premiere lecture, une revente de flux, mais **la limite n'est pas definie noir sur blanc dans le texte
que j'ai pu consulter**. A confirmer par ecrit aupres du fournisseur (team@the-odds-api.com) avant de vendre des abonnements.
Ce point reste une decision du proprietaire et un avis juridique est recommande.

## Variables Render (a saisir par le proprietaire, jamais dans le chat)
| Variable | Valeur | Role |
|---|---|---|
| ODDS_API_KEY | cle payante de la plateforme | **secret**, Render uniquement |
| ODDS_PROXY_ENABLED | true | interrupteur du scan central |
| ODDS_CACHE_SECONDS | 600 | validite des cotes |
| ODDS_MAX_LIGUES | 5 | ligues payantes par scan (max 12) |
| ODDS_BUDGET_MENSUEL | selon forfait | plafond de credits par mois (ou via le tableau de bord admin) |
| ODDS_QUOTA_JOUR_UTILISATEUR | 3000 (defaut) | anti-abus par utilisateur et par jour |

## Retour arriere (instantane)
Mettre `ODDS_PROXY_ENABLED=false` dans Render: `/odds-config` repond `actif=false` et l'application revient au mode a cle
personnelle, sans nouveau deploiement du site. Retour complet: redeploiement de la version serveur precedente (docs/ROLLBACK.md).

## Tests (local, fournisseur simule)
`tests/phase3/t8_p.py` (serveur, 25 controles), `tests/phase3/front15.py` (navigateur, Service Worker actif, 28 controles),
`t8_m.py` adapte (72), regression complete via `run_all.sh`.

## Versions et retour arriere du deploiement
- Version actuellement en production: 26.5.0 (commit b10eae1, deploiement Render dep-dciv5hu1egvs7395brvg).
- Cette livraison: 26.6.0, branche `scan-central`, non fusionnee dans `main`.
- Aucune migration de base de donnees: le retour vers 26.5.0 est un simple rollback Render (Events > Rollback).

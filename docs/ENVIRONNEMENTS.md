# Environnements DEV, QA et PROD

Principe: trois environnements qui ne partagent **ni base de donnees, ni secret, ni adresse, ni courriel reel**.

| | DEV | QA (preproduction) | PROD |
|---|---|---|---|
| Lieu | poste du developpeur | Render (offre gratuite) + site Netlify separe | Render + Netlify actuels |
| Base | Postgres Docker jetable | base Postgres separee, donnees fictives (`scripts/seed-qa.js`) | base actuelle |
| Secrets | valeurs d'exemple (`.env.dev.example`) | valeurs distinctes, saisies dans Render | valeurs reelles, saisies dans Render |
| Courriels | capteur local (MailHog) | bac a sable ou boite de test | fournisseur reel |
| Branche Git | branches de travail | `qa` | `main` |
| Deploiement | manuel | automatique depuis `qa` | seulement apres GO ecrit (docs/DEPLOIEMENT.md) |
| Autorisation | libre | libre | **explicite du proprietaire, chaque fois** |

Fichiers fournis (aucun ne contient de secret): `.env.dev.example`, `.env.qa.example`, `.env.prod.example` (liste de controle seulement),
`render.qa.yaml` (modele, secrets en `sync: false`), `docker-compose.dev.yml`, `scripts/seed-qa.js` (refuse de tourner hors DEV/QA
ou sur une base contenant un vrai compte).

## Creer la QA (une seule fois, avec ton autorisation)
1. GitHub: creer la branche `qa` a partir de la branche de travail validee (jamais directement de `main`).
2. Render: Blueprint > importer `render.qa.yaml` (ou creer a la main un Web Service nomme `analyseur-cotes-backend-qa`, offre Free, branche `qa`).
   Creer une base Postgres **distincte** (offre gratuite si disponible; les conditions de l'offre gratuite changent: verifie-les).
3. Render > Environment du service QA: saisir chaque variable de `.env.qa.example` (valeurs differentes de PROD; jamais collees dans une conversation).
4. Premier demarrage: la base est creee automatiquement. Puis, depuis le Shell de Render (QA seulement):
   `ENVIRONNEMENT=qa SEED_QA_CONFIRME=oui QA_SEED_PASSWORD='...' node scripts/seed-qa.js`
5. Netlify: nouveau site (nom different), deposer le dossier `pwa`. Dans la QA, l'adresse du serveur se regle dans l'ecran de connexion
   (« Reglage du serveur »), donc le meme dossier sert aux deux sites. Ajouter l'adresse du site QA dans `CORS_ORIGIN` de la QA.
6. Controle: `python3 outils/controle-post-deploiement.py https://<site-qa>.netlify.app v26.14`.

## Qui peut faire quoi
| Action | Claude (avec autorisation) | Toi seul |
|---|---|---|
| Ecrire et tester le code, preparer les fichiers, brancher `qa` sur GitHub | oui | |
| Creer le service QA et sa base sur Render (outils Render connectes) | oui, **seulement si tu l'autorises et si tu acceptes l'offre** | ou toi dans le tableau de bord |
| Lire les journaux, l'etat et les deploiements Render (lecture) | oui | |
| Saisir ou changer des variables Render | possible techniquement; **jamais** sans ton accord, et les valeurs secretes se saisissent chez toi | |
| Deposer le site sur Netlify | non (pas de connexion) | oui (glisser-deposer du zip decompresse) |
| Sauvegarde de la base de production, acces au fournisseur de la base | non | oui |
| Fournisseur de courriel (SMTP), webhook d'alerte, service de surveillance | non | oui (creation de comptes) |
| Souscrire une offre payante (Render, base, surveillance, courriel) | **jamais sans ton accord ecrit** | oui |
| Passer le depot GitHub en prive, rotation de cles | non | oui |
| Publier en production (fusion vers `main`, variables, migrations) | seulement sur ton ordre explicite | |

## Validation des 31 controles « corrige a confirmer »
Chacun est passe a « Valide localement » (preuve: test automatise, voir le rapport, tableau 6.4). Le passage a « Valide en preproduction » puis
« Valide en production » exige de repeter les controles listes au rapport (tableau 7) sur la QA, puis sur la production, en lecture seule dans la mesure du possible.
Ordre propose: (1) deployer le serveur et le site sur la QA; (2) lancer `tests/phase3/` contre la QA avec les comptes fictifs; (3) lancer
`controle-post-deploiement.py` sur le site QA; (4) seulement si tout est vert, demander l'autorisation de publication en production.

## Non-regression des algorithmes
`tests/phase3/nonreg_front.py` (site: memes entrees, ancienne et nouvelle version) et `tests/phase3/nonreg_srv.py` (serveur: memes coupons et resultats sur 26.3.2
et 26.5.0). A relancer avant chaque publication; le test echoue si une formule est modifiee (verifie par mutation volontaire).

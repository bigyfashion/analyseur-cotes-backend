# Tests de la phase 2 (execution locale uniquement)
Scripts utilises pour produire les preuves du rapport. Ils supposent: Postgres local (port 5544), un puits SMTP local avec STARTTLS
(`sink.js`, certificat auto-signe passe par NODE_EXTRA_CA_CERTS) et des variables d'environnement de test (`env_p2.sh`, non fourni: valeurs factices
JWT_SECRET, SETUP_TOKEN, DATABASE_URL local). Les chemins /tmp sont ceux de la session de travail: adapte-les avant de rejouer.
- t2.py: non-regression de la phase 1 (66 controles)
- t5.py / t6.py: phase 2 serveur (recuperation, 2e facteur, suspension, roles, coupons, limites partagees, matrice des droits, journaux)
- t7.py: serveur sous le role Postgres a moindre privilege
- front13.py: navigateur (Playwright) contre le site v26.13 servi avec la CSP reelle
- compat.py: site 26.13 avec l'ancien serveur 26.3.2 sur la base migree (retour arriere)

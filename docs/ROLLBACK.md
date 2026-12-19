# Sauvegarde et retour arriere (serveur 26.5.0)

## Avant tout deploiement
1. Sauvegarde: `DATABASE_URL=... ./scripts/backup.sh` (fichier `.dump` + empreinte SHA-256). Range-le hors du depot Git.
2. Test de restauration (a faire au moins une fois, puis apres chaque changement de schema):
   `ADMIN_DATABASE_URL=<serveur de test> SOURCE_DATABASE_URL=<base a verifier> ./scripts/restore-test.sh <fichier.dump>`
   Il restaure dans une base temporaire, compare le nombre de lignes de chaque table et supprime la base temporaire.
   Resultat attendu: `RESTAURATION VALIDEE`. Ne restaure jamais dans la base de production pour un simple test.
3. Note l'identifiant du dernier deploiement Render qui fonctionne (onglet Events) et l'archive du site Netlify actuel
   (Deploys > le deploiement actif > "Publish deploy" permet d'y revenir en un clic).

## Retour arriere du serveur (sans toucher aux donnees)
Les migrations 001 et 002 n'ajoutent que des colonnes (avec valeur par defaut), des tables, des fonctions et des declencheurs,
et elargissent une contrainte: les anciens serveurs fonctionnent sur la base migree (verifie par test).
**Danger demontre par test**: l'ancien 26.3.2 ignore le 2e facteur et la suspension. Sans preparation, un administrateur avec
2e facteur obtient l'acces administrateur avec le seul mot de passe, et un compte suspendu peut se connecter.

### Vers 26.4.0 (cas courant, sans danger de securite)
Render > Events > deploiement 26.4.0 > Rollback. Le 2e facteur et la suspension sont respectes. Seule difference: les comptes
non verifies par courriel peuvent se connecter (la verification est une nouveaute de 26.5.0).

### Vers 26.3.2 (seulement si indispensable)
Avant de basculer, **dans cet ordre**:
1. `MAINTENANCE_MODE=true` (aucun acces pendant la preparation).
2. `node scripts/retour-arriere.js etat` (lecture seule: liste ce qui sera neutralise).
3. `node scripts/retour-arriere.js preparer` (ajouter `--tous-les-admins` pour neutraliser aussi les admins sans 2e facteur):
   les administrateurs avec 2e facteur passent au role `abonne`, les comptes suspendus ou non verifies recoivent un hachage
   inutilisable, tous les jetons sont revoques. Les originaux sont conserves dans la base.
4. Rollback Render, puis retirer la maintenance. Les administrateurs retrouvent leur role via l'etape ci-dessous.
Pour revenir ensuite vers 26.5.0: redeployer, puis `node scripts/retour-arriere.js restaurer` (role et hachage restaures, un mot
de passe change entre-temps est conserve).

## Retour arriere complet des donnees (cas grave seulement)
`pg_restore --clean --if-exists --no-owner --dbname=<base> <fichier.dump>` apres avoir arrete le serveur. Tu perds tout ce qui a
ete ecrit depuis la sauvegarde (inscriptions, coupons, resultats): ne le fais que si les donnees sont corrompues.

## Retour arriere du site (Netlify)
Deploys > ancien deploiement > "Publish deploy". Le site v26.13 fonctionne avec le serveur 26.3.2 (nouveautes absentes), et
l'ancien site v26.12 fonctionne avec les serveurs 26.4.0 et 26.5.0 (l'inscription avec verification du courriel demande v26.14) (sauf pour un administrateur ayant active le 2e facteur: il lui faut v26.13).

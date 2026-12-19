# Sauvegarde et retour arriere (serveur 26.4.0)

## Avant tout deploiement
1. Sauvegarde: `DATABASE_URL=... ./scripts/backup.sh` (fichier `.dump` + empreinte SHA-256). Range-le hors du depot Git.
2. Test de restauration (a faire au moins une fois, puis apres chaque changement de schema):
   `ADMIN_DATABASE_URL=<serveur de test> SOURCE_DATABASE_URL=<base a verifier> ./scripts/restore-test.sh <fichier.dump>`
   Il restaure dans une base temporaire, compare le nombre de lignes de chaque table et supprime la base temporaire.
   Resultat attendu: `RESTAURATION VALIDEE`. Ne restaure jamais dans la base de production pour un simple test.
3. Note l'identifiant du dernier deploiement Render qui fonctionne (onglet Events) et l'archive du site Netlify actuel
   (Deploys > le deploiement actif > "Publish deploy" permet d'y revenir en un clic).

## Retour arriere du serveur (sans toucher aux donnees)
La migration 001 ne fait qu'ajouter des colonnes (avec valeur par defaut), des tables et des declencheurs: l'ancien
serveur 26.3.2 fonctionne sur la base migree (verifie par test). Donc: Render > Events > deploiement precedent > Rollback.
Consequences a connaitre:
- Les comptes qui avaient active la double authentification n'auront plus ce 2e facteur exige (l'ancien code l'ignore).
  Pour un retour arriere prolonge, desactive d'abord le 2e facteur des administrateurs ou reste sur 26.4.0.
- Les routes de recuperation par courriel, de suspension et de changement de role disparaissent.
- Les compteurs de limites repassent en memoire (sans danger).

## Retour arriere complet des donnees (cas grave seulement)
`pg_restore --clean --if-exists --no-owner --dbname=<base> <fichier.dump>` apres avoir arrete le serveur. Tu perds tout ce qui a
ete ecrit depuis la sauvegarde (inscriptions, coupons, resultats): ne le fais que si les donnees sont corrompues.

## Retour arriere du site (Netlify)
Deploys > ancien deploiement > "Publish deploy". Le site v26.13 fonctionne avec le serveur 26.3.2 (nouveautes absentes), et
l'ancien site v26.12 fonctionne avec le serveur 26.4.0 (sauf pour un administrateur ayant active le 2e facteur: il lui faut v26.13).

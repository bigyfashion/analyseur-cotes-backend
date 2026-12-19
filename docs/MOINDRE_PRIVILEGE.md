# Moindre privilege pour la base Postgres

Objectif: que le compte utilise par le serveur ne puisse ni creer, ni modifier, ni supprimer des
tables, et ne puisse jamais modifier ou effacer l'historique des coupons ni le journal d'audit,
meme si le serveur etait compromis.

## Etapes (a faire par le proprietaire, une seule fois)

1. Fais une sauvegarde (`scripts/backup.sh`, voir `docs/ROLLBACK.md`).
2. Avec le compte administrateur de la base, execute `db/roles.sql` (voir l'en-tete du fichier pour
   la commande; les deux mots de passe se generent aleatoirement et ne se partagent pas).
3. Sur l'hebergeur du serveur, remplace `DATABASE_URL` par l'adresse du role `analyseur_app` et ajoute
   `SKIP_SCHEMA_INIT=true`. Le serveur ne tente plus de modifier le schema au demarrage.
4. A chaque mise a jour qui change le schema (nouvelle migration dans `db/migrations/`):
   `DATABASE_URL=<adresse du role analyseur_migrate> npm run init-db`, puis relance `db/roles.sql`
   si une table a ete ajoutee, puis deploie le serveur.
5. Verifie dans les journaux du demarrage la ligne `db_diagnostic`: `compte_superutilisateur` doit
   etre `false` et `compte_proprietaire_des_tables` doit valoir `0`.

## Ce que le role applicatif peut faire

| Table | Droits |
|---|---|
| users, subscriptions, payment_transactions, subscription_plans, payment_methods, app_settings, refresh_tokens, password_reset_tokens, mfa_recovery_codes, rate_limits | lire, ajouter, modifier, supprimer |
| security_log | lire, ajouter, supprimer (purge des lignes anciennes) |
| admin_audit_log | lire, ajouter seulement |
| coupons, coupon_results | lire, ajouter seulement (en plus, des declencheurs interdisent tout UPDATE/DELETE) |

## Verification
La suite `tests/` du depot de travail (`t6_roles.py`) cree les deux roles dans une base de test et
prouve: l'application fonctionne avec `analyseur_app` + `SKIP_SCHEMA_INIT=true`, et ce role recoit
`permission denied` sur CREATE TABLE, DROP TABLE, DELETE sur coupons et UPDATE sur admin_audit_log.

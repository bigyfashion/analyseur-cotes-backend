-- Moindre privilege pour Postgres: deux roles distincts.
--   analyseur_migrate : proprietaire des tables, sert uniquement a creer/modifier le schema
--                       (npm run init-db, ou le demarrage avec SKIP_SCHEMA_INIT absent).
--   analyseur_app     : utilise par le serveur en fonctionnement normal. Aucun droit de creer,
--                       modifier ou supprimer des tables; seulement les operations dont l'API a besoin.
--
-- Execution (par le proprietaire, avec le compte administrateur de la base, UNE FOIS):
--   psql "$ADMIN_DATABASE_URL" -v app_password="'mot-de-passe-long-1'" -v migrate_password="'mot-de-passe-long-2'" -f db/roles.sql
-- (genere deux mots de passe aleatoires distincts; ne les colle jamais dans une conversation)
-- Ensuite: le serveur utilise DATABASE_URL = adresse du role analyseur_app avec SKIP_SCHEMA_INIT=true,
-- et DATABASE_MIGRATE_URL / npm run init-db utilise analyseur_migrate lors des mises a jour du schema.
-- A relancer apres chaque migration qui ajoute une table (les GRANT ci-dessous sont repris).

DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'analyseur_migrate') THEN
    CREATE ROLE analyseur_migrate LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
  END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'analyseur_app') THEN
    CREATE ROLE analyseur_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE;
  END IF;
END $$;
ALTER ROLE analyseur_migrate PASSWORD :migrate_password;
ALTER ROLE analyseur_app PASSWORD :app_password;

-- Le role de migration possede le schema et les objets
DO $$ BEGIN EXECUTE format('GRANT ALL ON DATABASE %I TO analyseur_migrate', current_database()); END $$;
GRANT ALL ON SCHEMA public TO analyseur_migrate;
DO $$ DECLARE r record; BEGIN
  FOR r IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
    EXECUTE format('ALTER TABLE public.%I OWNER TO analyseur_migrate', r.tablename);
  END LOOP;
  FOR r IN SELECT sequencename FROM pg_sequences WHERE schemaname = 'public' LOOP
    EXECUTE format('ALTER SEQUENCE public.%I OWNER TO analyseur_migrate', r.sequencename);
  END LOOP;
  FOR r IN SELECT p.oid::regprocedure AS f FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public' LOOP
    EXECUTE format('ALTER FUNCTION %s OWNER TO analyseur_migrate', r.f);
  END LOOP;
END $$;

-- Role de l'application: aucun droit de definition
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO analyseur_app;
REVOKE CREATE ON SCHEMA public FROM analyseur_app;
GRANT CONNECT ON DATABASE :"DBNAME" TO analyseur_app;

GRANT SELECT, INSERT, UPDATE, DELETE ON users, subscriptions, payment_transactions, subscription_plans,
  payment_methods, app_settings, refresh_tokens, password_reset_tokens, mfa_recovery_codes, rate_limits,
  email_verification_tokens, api_usage_daily, api_provider_quota TO analyseur_app;
-- schema_flags: lecture seulement pour l'application (les marqueurs de transition sont ecrits par la migration
-- et par scripts/retour-arriere.js, execute avec le compte de migration)
GRANT SELECT ON schema_flags TO analyseur_app;
-- Journal de securite: ajout et lecture SEULEMENT. La purge passe par la fonction purger_journal_securite(),
-- qui ne supprime jamais ce qui a moins de 30 jours: un compte applicatif compromis ne peut pas effacer les traces.
GRANT SELECT, INSERT ON security_log TO analyseur_app;
GRANT EXECUTE ON FUNCTION purger_journal_securite(INTEGER) TO analyseur_app;
-- Journal d'audit des administrateurs: ajout et lecture seulement (jamais modifie ni efface par l'application)
GRANT SELECT, INSERT ON admin_audit_log TO analyseur_app;
-- Coupons: publication et lecture; resultat enregistre une seule fois; aucune modification ni suppression
GRANT SELECT, INSERT ON coupons, coupon_results, coupon_rectifications TO analyseur_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO analyseur_app;
GRANT EXECUTE ON FUNCTION horodatage_utc() TO analyseur_app;

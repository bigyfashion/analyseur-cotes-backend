#!/usr/bin/env bash
# Test de restauration: remet une sauvegarde dans une base TEMPORAIRE, compare le nombre de lignes
# de chaque table avec la base source, puis supprime la base temporaire. Ne touche jamais a la base source.
# Usage: ADMIN_DATABASE_URL="postgres://admin@hote/postgres" SOURCE_DATABASE_URL="postgres://.../analyseur" \
#        ./scripts/restore-test.sh sauvegardes/analyseur-XXXX.dump
# ADMIN_DATABASE_URL: compte pouvant creer une base (sur Render/hebergeur, utilise une base de test locale
# ou un second serveur: ne restaure jamais dans la base de production).
set -euo pipefail
: "${ADMIN_DATABASE_URL:?requis}"; : "${SOURCE_DATABASE_URL:?requis}"
DUMP="${1:?chemin de la sauvegarde requis}"
sha256sum -c "$DUMP.sha256" >/dev/null && echo "empreinte du fichier: OK"
TMPDB="restore_test_$(date -u +%s)"
psql "$ADMIN_DATABASE_URL" -qc "CREATE DATABASE $TMPDB"
# Meme serveur et memes parametres que ADMIN_DATABASE_URL, mais avec la base temporaire
URL_TMP=$(printf "%s" "$ADMIN_DATABASE_URL" | sed -E "s#^(postgres(ql)?://[^/]+/)[^?]*#\\1$TMPDB#")
trap 'psql "$ADMIN_DATABASE_URL" -qc "DROP DATABASE IF EXISTS $TMPDB" >/dev/null' EXIT
pg_restore --no-owner --no-privileges --dbname="$URL_TMP" "$DUMP"
TABLES=$(psql "$SOURCE_DATABASE_URL" -tAc "select tablename from pg_tables where schemaname='public' order by 1")
ECHEC=0
for t in $TABLES; do
  A=$(psql "$SOURCE_DATABASE_URL" -tAc "select count(*) from public.$t")
  B=$(psql "$URL_TMP" -tAc "select count(*) from public.$t")
  if [ "$A" = "$B" ]; then printf "  %-26s %s\n" "$t" "$B"; else printf "  %-26s ECART source=%s restauree=%s\n" "$t" "$A" "$B"; ECHEC=1; fi
done
[ "$ECHEC" = 0 ] && echo "RESTAURATION VALIDEE (tous les comptes de lignes concordent)" || { echo "ECHEC de la restauration" >&2; exit 1; }

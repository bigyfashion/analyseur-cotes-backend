#!/usr/bin/env bash
# Sauvegarde complete de la base Postgres (format compressé pg_dump -Fc).
# Usage:   DATABASE_URL="postgres://..." ./scripts/backup.sh [dossier]      (dossier par defaut: ./sauvegardes)
# La sauvegarde contient les comptes (empreintes de mots de passe), les abonnements, les coupons et
# les journaux: range-la dans un endroit prive et chiffre, jamais dans le depot Git.
set -euo pipefail
: "${DATABASE_URL:?DATABASE_URL est requis}"
DEST="${1:-./sauvegardes}"
mkdir -p "$DEST"; chmod 700 "$DEST"
FICHIER="$DEST/analyseur-$(date -u +%Y%m%dT%H%M%SZ).dump"
umask 077
pg_dump --format=custom --no-owner --no-privileges --dbname="$DATABASE_URL" --file="$FICHIER"
# Verification immediate: le fichier doit etre lisible et contenir les tables attendues
TABLES=$(pg_restore --list "$FICHIER" | grep -c "TABLE DATA" || true)
if [ "$TABLES" -lt 10 ]; then echo "ECHEC: sauvegarde incomplete ($TABLES tables)" >&2; exit 1; fi
sha256sum "$FICHIER" > "$FICHIER.sha256"
echo "OK: $FICHIER ($TABLES tables, $(du -h "$FICHIER" | cut -f1)); empreinte dans $FICHIER.sha256"

#!/usr/bin/env bash
# Controle AVANT toute publication susceptible de declencher un deploiement ou une migration (lot J).
# Sur Render, un "git push" sur la branche principale deploie tout de suite (et migre la base au demarrage):
# ce script doit donc etre vert AVANT ce push.
#   DATABASE_URL=<base a proteger> ADMIN_DATABASE_URL=<serveur de TEST pouvant creer une base> ./scripts/preflight-deploiement.sh
# Etapes: (1) sauvegarde complete + empreinte, (2) restauration dans une base temporaire et comparaison de chaque
# table, (3) sauvegarde de moins de 15 minutes, (4) liste des migrations a appliquer. Resultat: PRET ou ARRET
# (code de sortie 0 ou 1). Aucune ecriture dans la base source.
set -uo pipefail
: "${DATABASE_URL:?DATABASE_URL (base a proteger) est requis}"
: "${ADMIN_DATABASE_URL:?ADMIN_DATABASE_URL (serveur de TEST pour la restauration) est requis}"
DIR="$(cd "$(dirname "$0")" && pwd)"
DEST="${BACKUP_DIR:-$DIR/../sauvegardes}"
arret() { echo; echo "ARRET: $1" >&2; echo "Ne publie rien (pas de push, pas de changement de variable) tant que ce controle n'est pas vert." >&2; exit 1; }

echo "== 1/4 Sauvegarde"
SORTIE=$("$DIR/backup.sh" "$DEST") || arret "la sauvegarde a echoue"
echo "$SORTIE"
FICHIER=$(echo "$SORTIE" | sed -n 's/^OK: \([^ ]*\) .*/\1/p')
[ -f "$FICHIER" ] || arret "fichier de sauvegarde introuvable"

echo "== 2/4 Restauration de controle (base temporaire, supprimee ensuite)"
SOURCE_DATABASE_URL="$DATABASE_URL" "$DIR/restore-test.sh" "$FICHIER" || arret "la restauration de controle a echoue ou une table ne concorde pas"

echo "== 3/4 Fraicheur"
AGE=$(( $(date +%s) - $(stat -c %Y "$FICHIER") ))
[ "$AGE" -lt 900 ] || arret "la sauvegarde date de plus de 15 minutes"
echo "  sauvegarde de $AGE secondes"

echo "== 4/4 Migrations"
for f in "$DIR"/../db/migrations/*.sql; do echo "  sera (re)jouee au demarrage, idempotente: $(basename "$f")"; done
echo
echo "PRET: sauvegarde verifiee ($FICHIER). Range-la hors du depot Git. Tu peux publier."

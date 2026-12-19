// Retour arriere SECURISE du serveur 26.5.0 / 26.4.0 vers 26.3.2 (voir docs/DEPLOIEMENT.md).
//
// Pourquoi: l'ancien serveur 26.3.2 ne connait ni la double authentification ni la suspension de comptes.
// Sans precaution, un administrateur protege par un 2e facteur pourrait redevenir administrateur avec son
// seul mot de passe, et un compte suspendu pourrait se reconnecter. Ce script neutralise ces comptes AVANT
// de lancer l'ancien serveur, et les remet en etat APRES le retour a la version recente. Aucune donnee n'est
// supprimee; tout est reversible.
//
//   node scripts/retour-arriere.js etat
//   node scripts/retour-arriere.js preparer [--tous-les-admins]     (avant de lancer l'ancien serveur)
//   node scripts/retour-arriere.js restaurer                        (apres le retour a 26.4.0 ou plus recent)
//
// preparer: les administrateurs avec 2e facteur (ou tous avec --tous-les-admins) passent au role 'abonne'
//           (leur role d'origine est conserve dans role_avant_retour); les comptes suspendus ou dont le courriel
//           n'est pas encore verifie (inscriptions en attente) recoivent un
//           hachage inutilisable (l'original est conserve dans hash_avant_retour); toutes leurs sessions sont coupees.
//           L'administration n'est alors possible que depuis la base (scripts) tant que l'ancien serveur tourne.
require("dotenv").config();
const db = require("../db");

const MARQUE_HASH = "!retour-arriere-compte-suspendu";

async function etat() {
  const r = await db.get(`SELECT
      count(*) FILTER (WHERE role_avant_retour IS NOT NULL)::int AS roles_neutralises,
      count(*) FILTER (WHERE hash_avant_retour IS NOT NULL)::int AS comptes_bloques,
      count(*) FILTER (WHERE role = 'administrateur' AND mfa_active = 1)::int AS admins_mfa_actifs,
      count(*) FILTER (WHERE role = 'administrateur')::int AS admins,
      count(*) FILTER (WHERE statut_compte = 'suspendu')::int AS suspendus,
      count(*) FILTER (WHERE courriel_verifie_at IS NULL)::int AS non_verifies
    FROM users`);
  console.log(JSON.stringify(r));
  return r;
}

async function preparer(tous) {
  const client = await db.pool.connect();
  try {
    await client.query("BEGIN");
    const roles = await client.query(
      `UPDATE users SET role_avant_retour = role, role = 'abonne', token_version = token_version + 1
       WHERE role = 'administrateur' AND role_avant_retour IS NULL AND ($1 OR mfa_active = 1)
       RETURNING id`,
      [tous]
    );
    const susp = await client.query(
      `UPDATE users SET hash_avant_retour = password_hash, password_hash = $1, token_version = token_version + 1
       WHERE (statut_compte = 'suspendu' OR courriel_verifie_at IS NULL) AND hash_avant_retour IS NULL AND password_hash <> $1
       RETURNING id`,
      [MARQUE_HASH]
    );
    const ids = [...roles.rows, ...susp.rows].map((r) => r.id);
    if (ids.length) await client.query("DELETE FROM refresh_tokens WHERE user_id = ANY($1)", [ids]);
    await client.query("INSERT INTO schema_flags (name) VALUES ('retour_arriere_prepare') ON CONFLICT (name) DO UPDATE SET applied_at = horodatage_utc()");
    await client.query("COMMIT");
    console.log(`Prepare: ${roles.rowCount} administrateur(s) neutralise(s), ${susp.rowCount} compte(s) suspendu(s) ou non verifie(s) bloque(s). Sessions coupees.`);
  } catch (e) {
    await client.query("ROLLBACK");
    throw e;
  } finally {
    client.release();
  }
}

async function restaurer() {
  const client = await db.pool.connect();
  try {
    await client.query("BEGIN");
    const roles = await client.query(
      `UPDATE users SET role = role_avant_retour, role_avant_retour = NULL, token_version = token_version + 1
       WHERE role_avant_retour IS NOT NULL RETURNING id`
    );
    // Le hachage d'origine n'est remis que si le compte porte encore la marque (pas de mot de passe change entre-temps)
    const hash = await client.query(
      `UPDATE users SET password_hash = hash_avant_retour, hash_avant_retour = NULL, token_version = token_version + 1
       WHERE hash_avant_retour IS NOT NULL AND password_hash = $1 RETURNING id`,
      [MARQUE_HASH]
    );
    await client.query("UPDATE users SET hash_avant_retour = NULL WHERE hash_avant_retour IS NOT NULL");
    await client.query("DELETE FROM schema_flags WHERE name = 'retour_arriere_prepare'");
    await client.query("COMMIT");
    console.log(`Restaure: ${roles.rowCount} role(s) administrateur, ${hash.rowCount} compte(s) remis en etat.`);
  } catch (e) {
    await client.query("ROLLBACK");
    throw e;
  } finally {
    client.release();
  }
}

const [cmd, ...args] = process.argv.slice(2);
const actions = { etat, preparer: () => preparer(args.includes("--tous-les-admins")), restaurer };
if (!actions[cmd]) {
  console.error("Usage: node scripts/retour-arriere.js etat | preparer [--tous-les-admins] | restaurer");
  process.exit(1);
}
actions[cmd]()
  .then(async () => {
    if (cmd !== "etat") await etat();
    await db.pool.end();
  })
  .catch((e) => {
    console.error("ECHEC:", e.message);
    process.exit(1);
  });

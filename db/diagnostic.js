// Diagnostic ecrit dans les journaux au demarrage: chiffrement de la connexion a la base et
// privileges du compte de base de donnees. Aucune adresse, aucun mot de passe n'est affiche.
const db = require("./index");
const { alerter } = require("../services/alerts");

async function diagnostic() {
  const info = { niveau: "INFO", event: "db_diagnostic" };
  try {
    const url = process.env.DATABASE_URL || "";
    let sslmode = "absent";
    try {
      sslmode = new URL(url).searchParams.get("sslmode") || "absent";
    } catch {}
    info.sslmode_url = sslmode;
    info.database_ssl_env = process.env.DATABASE_SSL || "non defini";
    // Reglage SSL EFFECTIF du client (apres fusion de l'adresse de connexion et du code): c'est lui
    // qui dit si le certificat du serveur de base est verifie.
    const client = await db.pool.connect();
    try {
      const ssl = client.connectionParameters && client.connectionParameters.ssl;
      info.certificat_verifie = ssl === false || ssl === undefined ? false : typeof ssl === "object" ? ssl.rejectUnauthorized !== false : !!ssl;
    } finally {
      client.release();
    }
    const s = await db.get("SELECT ssl, version, cipher FROM pg_stat_ssl WHERE pid = pg_backend_pid()");
    info.connexion_chiffree = !!(s && s.ssl);
    if (s && s.ssl) info.tls = s.version;
    const r = await db.get("SELECT rolsuper, rolcreaterole, rolcreatedb FROM pg_roles WHERE rolname = current_user");
    const t = await db.get(
      "SELECT count(*)::int AS proprietaire FROM pg_tables WHERE schemaname = 'public' AND tableowner = current_user"
    );
    info.compte_superutilisateur = !!(r && r.rolsuper);
    info.compte_peut_creer_roles = !!(r && r.rolcreaterole);
    info.compte_proprietaire_des_tables = t ? t.proprietaire : null;
    console.log(JSON.stringify(info));
    if (info.connexion_chiffree && !info.certificat_verifie) {
      console.warn(JSON.stringify({ niveau: "ALERTE", event: "db_ssl_non_verifie", message: "La connexion a la base est chiffree mais le certificat du serveur n'est pas verifie (voir DATABASE_SSL_VERIFY dans le README)." }));
      alerter("db_ssl_non_verifie", {}).catch(() => {});
    }
    if (r && r.rolsuper) {
      console.warn(JSON.stringify({ niveau: "ALERTE", event: "db_privileges_excessifs", message: "Le compte de base est superutilisateur: cree un compte limite (voir docs/MOINDRE_PRIVILEGE.md)." }));
      alerter("db_privileges_excessifs", {}).catch(() => {});
    }
    return info;
  } catch (e) {
    console.warn(JSON.stringify({ niveau: "INFO", event: "db_diagnostic_incomplet", message: String(e.message).slice(0, 120) }));
    return info;
  }
}

module.exports = { diagnostic };

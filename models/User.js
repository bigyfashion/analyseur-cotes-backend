const db = require("../db");

const { hacher, comparer, hacherSync } = require("../services/hash");

// Hachage factice, calcule une fois au demarrage: sert a depenser le meme temps quand le
// courriel est inconnu, pour que le temps de reponse ne revele pas quels comptes existent.
const FAUX_HASH = hacherSync("faux-mot-de-passe-pour-egaliser-le-temps");

const User = {
  // verifie: true = courriel considere comme verifie (verification inactive ou compte cree par un script);
  // false = en attente de verification par lien (inscription avec verification obligatoire).
  async create(email, plainPassword, role = "abonne", { verifie = true } = {}) {
    const hash = await hacher(plainPassword);
    const row = await db.get(
      `INSERT INTO users (email, password_hash, role, courriel_verifie_at, courriel_verifie_via)
       VALUES ($1, $2, $3, ${verifie ? "horodatage_utc()" : "NULL"}, $4) RETURNING id`,
      [email.toLowerCase().trim(), hash, role, verifie ? "non_exigee" : "inscription"]
    );
    return User.findById(row.id);
  },

  async findByEmail(email) {
    return db.get("SELECT * FROM users WHERE email = $1", [String(email).toLowerCase().trim()]);
  },

  async findById(id) {
    return db.get("SELECT * FROM users WHERE id = $1", [id]);
  },

  // Change le mot de passe ET coupe toutes les sessions existantes du compte.
  // Un nouveau mot de passe (72 octets maximum, impose par la validation) ferme aussi la tolerance
  // de transition des anciens comptes (mdp_ancien_format).
  async setPassword(id, plainPassword) {
    const hash = await hacher(plainPassword);
    await db.query(
      "UPDATE users SET password_hash = $1, token_version = token_version + 1, mdp_ancien_format = FALSE, hash_avant_retour = NULL WHERE id = $2",
      [hash, id]
    );
  },

  async bumpTokenVersion(id) {
    await db.query("UPDATE users SET token_version = token_version + 1 WHERE id = $1", [id]);
  },

  // user peut etre undefined (courriel inconnu): on compare alors au faux hachage.
  // bcrypt ne lit que les 72 premiers octets: sans garde, "motdepasse72octets" + n'importe quoi ouvrirait
  // le compte. Au-dela de 72 octets on refuse (apres le meme travail, pour le meme temps), SAUF pour un
  // compte cree avant cette limite (mdp_ancien_format): son mot de passe d'origine pouvait depasser 72
  // octets, donc la comparaison tronquee reste possible UNE fois, et la session ouverte n'a le droit que
  // de changer le mot de passe (voir middleware/auth.js). Retourne { ok, tronque }.
  async verifierMotDePasse(user, plainPassword) {
    const trop_long = Buffer.byteLength(String(plainPassword), "utf8") > 72;
    if (!trop_long) {
      const ok = await comparer(plainPassword, user ? user.password_hash : FAUX_HASH);
      return { ok: !!user && ok, tronque: false };
    }
    if (user && user.mdp_ancien_format) {
      const ok = await comparer(plainPassword, user.password_hash);
      return { ok, tronque: ok };
    }
    await comparer("", FAUX_HASH); // meme travail, refus
    return { ok: false, tronque: false };
  },

  // Version booleenne stricte: jamais de tolerance (changement de role, double authentification...).
  async verifyPassword(user, plainPassword) {
    const r = await User.verifierMotDePasse(user, plainPassword);
    return r.ok && !r.tronque;
  },

  // Jamais renvoyer password_hash, token_version ni les secrets de double authentification au client
  toPublic(user) {
    if (!user) return null;
    const { password_hash, token_version, mfa_secret_enc, mfa_dernier_pas, role_avant_retour, hash_avant_retour, mdp_ancien_format, ...pub } = user;
    return { ...pub, mfa_active: !!pub.mfa_active };
  },

  async setStatut(id, statut) {
    await db.query("UPDATE users SET statut_compte = $1, token_version = token_version + 1 WHERE id = $2", [statut, id]);
  },

  async setRole(id, role) {
    await db.query("UPDATE users SET role = $1, token_version = token_version + 1 WHERE id = $2", [role, id]);
  },

  async compterAdminsActifs(sauf = null) {
    const r = await db.get(
      "SELECT count(*)::int AS n FROM users WHERE role = 'administrateur' AND statut_compte = 'actif' AND ($1::int IS NULL OR id <> $1)",
      [sauf]
    );
    return r.n;
  },

  async listerPourAdmin() {
    return db.all(
      "SELECT id, email, role, statut_compte, mfa_active, (courriel_verifie_at IS NOT NULL) AS courriel_verifie, created_at FROM users ORDER BY id DESC LIMIT 500"
    );
  },
};

module.exports = User;

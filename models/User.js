const db = require("../db");
const bcrypt = require("bcryptjs");

const SALT_ROUNDS = 12;

// Hachage factice, calcule une fois au demarrage: sert a depenser le meme temps quand le
// courriel est inconnu, pour que le temps de reponse ne revele pas quels comptes existent.
const FAUX_HASH = bcrypt.hashSync("faux-mot-de-passe-pour-egaliser-le-temps", SALT_ROUNDS);

const User = {
  async create(email, plainPassword, role = "abonne") {
    const hash = await bcrypt.hash(plainPassword, SALT_ROUNDS);
    const row = await db.get(
      "INSERT INTO users (email, password_hash, role) VALUES ($1, $2, $3) RETURNING id",
      [email.toLowerCase().trim(), hash, role]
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
  async setPassword(id, plainPassword) {
    const hash = await bcrypt.hash(plainPassword, SALT_ROUNDS);
    await db.query("UPDATE users SET password_hash = $1, token_version = token_version + 1 WHERE id = $2", [hash, id]);
  },

  async bumpTokenVersion(id) {
    await db.query("UPDATE users SET token_version = token_version + 1 WHERE id = $1", [id]);
  },

  // user peut etre undefined (courriel inconnu): on compare alors au faux hachage.
  // bcrypt ne lit que les 72 premiers octets: sans cette garde, "motdepasse72octets" + n'importe quoi
  // ouvrirait le compte. Au-dela de 72 octets on refuse (apres le meme travail, pour le meme temps).
  async verifyPassword(user, plainPassword) {
    const trop_long = Buffer.byteLength(String(plainPassword), "utf8") > 72;
    const ok = await bcrypt.compare(trop_long ? "" : plainPassword, user && !trop_long ? user.password_hash : FAUX_HASH);
    return !!user && !trop_long && ok;
  },

  // Jamais renvoyer password_hash, token_version ni les secrets de double authentification au client
  toPublic(user) {
    if (!user) return null;
    const { password_hash, token_version, mfa_secret_enc, mfa_dernier_pas, ...pub } = user;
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
      "SELECT id, email, role, statut_compte, mfa_active, created_at FROM users ORDER BY id DESC LIMIT 500"
    );
  },
};

module.exports = User;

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
  async verifyPassword(user, plainPassword) {
    const ok = await bcrypt.compare(plainPassword, user ? user.password_hash : FAUX_HASH);
    return !!user && ok;
  },

  // Jamais renvoyer password_hash ni token_version au client
  toPublic(user) {
    if (!user) return null;
    const { password_hash, token_version, ...pub } = user;
    return pub;
  },
};

module.exports = User;

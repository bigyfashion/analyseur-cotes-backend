const db = require("../db");
const bcrypt = require("bcryptjs");

const SALT_ROUNDS = 12;

const User = {
  async create(email, plainPassword, role = "abonne") {
    const hash = bcrypt.hashSync(plainPassword, SALT_ROUNDS);
    const row = await db.get(
      "INSERT INTO users (email, password_hash, role) VALUES ($1, $2, $3) RETURNING id",
      [email.toLowerCase().trim(), hash, role]
    );
    return User.findById(row.id);
  },

  async findByEmail(email) {
    return db.get("SELECT * FROM users WHERE email = $1", [email.toLowerCase().trim()]);
  },

  async findById(id) {
    return db.get("SELECT * FROM users WHERE id = $1", [id]);
  },

  async setPassword(id, plainPassword) {
    const hash = bcrypt.hashSync(plainPassword, SALT_ROUNDS);
    await db.query("UPDATE users SET password_hash = $1 WHERE id = $2", [hash, id]);
  },

  verifyPassword(user, plainPassword) {
    return bcrypt.compareSync(plainPassword, user.password_hash);
  },

  // Jamais renvoyer password_hash au client
  toPublic(user) {
    if (!user) return null;
    const { password_hash, ...pub } = user;
    return pub;
  },
};

module.exports = User;

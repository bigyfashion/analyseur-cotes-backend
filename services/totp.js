// Mot de passe a usage unique base sur le temps (TOTP, RFC 6238), sans dependance externe.
// Compatible avec Google Authenticator, Microsoft Authenticator, Authy, 1Password, Bitwarden...
const crypto = require("crypto");

const ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
const PAS = 30; // secondes
const CHIFFRES = 6;

function base32Encode(buf) {
  let bits = 0, valeur = 0, out = "";
  for (const octet of buf) {
    valeur = (valeur << 8) | octet;
    bits += 8;
    while (bits >= 5) {
      out += ALPHABET[(valeur >>> (bits - 5)) & 31];
      bits -= 5;
    }
  }
  if (bits > 0) out += ALPHABET[(valeur << (5 - bits)) & 31];
  return out;
}

function base32Decode(texte) {
  let bits = 0, valeur = 0;
  const out = [];
  for (const c of String(texte).replace(/=+$/, "").toUpperCase()) {
    const i = ALPHABET.indexOf(c);
    if (i < 0) throw new Error("base32 invalide");
    valeur = (valeur << 5) | i;
    bits += 5;
    if (bits >= 8) {
      out.push((valeur >>> (bits - 8)) & 255);
      bits -= 8;
    }
  }
  return Buffer.from(out);
}

function genererSecret() {
  return base32Encode(crypto.randomBytes(20)); // 160 bits
}

function codePourPas(secretB32, pas) {
  const cle = base32Decode(secretB32);
  const compteur = Buffer.alloc(8);
  compteur.writeBigUInt64BE(BigInt(pas));
  const h = crypto.createHmac("sha1", cle).update(compteur).digest();
  const off = h[h.length - 1] & 15;
  const n = ((h[off] & 127) << 24) | (h[off + 1] << 16) | (h[off + 2] << 8) | h[off + 3];
  return String(n % 10 ** CHIFFRES).padStart(CHIFFRES, "0");
}

// Verifie un code a 6 chiffres avec une tolerance de +/- 1 pas (30 s). Renvoie le pas accepte,
// ou null. Le pas permet de refuser qu'un meme code serve deux fois (rejeu).
function verifier(secretB32, code, maintenant = Date.now()) {
  if (!/^\d{6}$/.test(String(code))) return null;
  const pasActuel = Math.floor(maintenant / 1000 / PAS);
  for (const d of [0, -1, 1]) {
    const pas = pasActuel + d;
    const attendu = Buffer.from(codePourPas(secretB32, pas));
    const recu = Buffer.from(String(code));
    if (attendu.length === recu.length && crypto.timingSafeEqual(attendu, recu)) return pas;
  }
  return null;
}

function uriOtpauth(secretB32, email, emetteur = "Analyseur de cotes") {
  return `otpauth://totp/${encodeURIComponent(emetteur)}:${encodeURIComponent(email)}?secret=${secretB32}&issuer=${encodeURIComponent(emetteur)}&algorithm=SHA1&digits=${CHIFFRES}&period=${PAS}`;
}

// Chiffrement du secret au repos (AES-256-GCM). La cle vient de MFA_ENCRYPTION_KEY si definie,
// sinon elle est derivee de JWT_SECRET (changer JWT_SECRET obligerait alors a reactiver le 2e facteur).
function cleChiffrement() {
  const source = process.env.MFA_ENCRYPTION_KEY || process.env.JWT_SECRET || "";
  return Buffer.from(crypto.hkdfSync("sha256", source, "analyseur-mfa", "chiffrement-secret-totp", 32));
}
function chiffrer(texte) {
  const iv = crypto.randomBytes(12);
  const c = crypto.createCipheriv("aes-256-gcm", cleChiffrement(), iv);
  const enc = Buffer.concat([c.update(texte, "utf8"), c.final()]);
  return [iv, c.getAuthTag(), enc].map((b) => b.toString("base64")).join(".");
}
function dechiffrer(valeur) {
  const [iv, tag, enc] = valeur.split(".").map((p) => Buffer.from(p, "base64"));
  const d = crypto.createDecipheriv("aes-256-gcm", cleChiffrement(), iv);
  d.setAuthTag(tag);
  return Buffer.concat([d.update(enc), d.final()]).toString("utf8");
}

// Empreinte des codes de secours: HMAC-SHA256 avec une cle du serveur (derivee de la meme source, mais
// distincte). Un code de secours n'a que ~50 bits: un simple SHA-256 se retrouverait par force brute si la
// base fuyait; avec la cle du serveur, la base seule ne suffit pas.
function empreinteCodeSecours(codeNormalise) {
  const source = process.env.MFA_ENCRYPTION_KEY || process.env.JWT_SECRET || "";
  const cle = Buffer.from(crypto.hkdfSync("sha256", source, "analyseur-mfa", "empreinte-codes-secours", 32));
  return "h1:" + crypto.createHmac("sha256", cle).update(codeNormalise).digest("hex");
}

module.exports = { empreinteCodeSecours, genererSecret, verifier, codePourPas, uriOtpauth, chiffrer, dechiffrer, base32Encode, base32Decode };

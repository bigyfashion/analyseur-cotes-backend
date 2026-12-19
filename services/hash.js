// Hachage des mots de passe. Par defaut: bcryptjs (JavaScript pur), cout 12.
// Option: BCRYPT_IMPL=native utilise le module natif "bcrypt" s'il est installe (npm i bcrypt), beaucoup
// plus rapide. Les hachages sont compatibles dans les deux sens ($2a$/$2b$). Si le module natif est
// demande mais absent, on retombe sur bcryptjs et on le signale: jamais d'echec de demarrage.
// Le cout ne peut JAMAIS etre abaisse: BCRYPT_COST inferieur a 12 est ignore (avec une alerte); maximum 14.
const bcryptjs = require("bcryptjs");

const COUT_MINIMUM = 12;
function cout() {
  const demande = parseInt(process.env.BCRYPT_COST || String(COUT_MINIMUM), 10);
  if (!Number.isFinite(demande)) return COUT_MINIMUM;
  if (demande < COUT_MINIMUM) {
    if (!cout._averti) {
      cout._averti = true;
      console.warn(JSON.stringify({ niveau: "ALERTE", event: "bcrypt_cout_ignore", message: `BCRYPT_COST=${demande} est inferieur au minimum ${COUT_MINIMUM}: ignore.` }));
    }
    return COUT_MINIMUM;
  }
  return Math.min(14, demande);
}

let natif = null;
let implementation = "bcryptjs";
if (process.env.BCRYPT_IMPL === "native") {
  try {
    natif = require("bcrypt");
    implementation = "bcrypt (natif)";
  } catch {
    console.warn(JSON.stringify({ niveau: "ALERTE", event: "bcrypt_natif_absent", message: "BCRYPT_IMPL=native mais le module bcrypt n'est pas installe: bcryptjs est utilise." }));
  }
}

const lib = () => natif || bcryptjs;

module.exports = {
  implementation: () => implementation,
  cout,
  hacher: (motDePasse) => lib().hash(motDePasse, cout()),
  comparer: (motDePasse, hash) => lib().compare(motDePasse, hash),
  hacherSync: (motDePasse) => lib().hashSync(motDePasse, cout()),
};

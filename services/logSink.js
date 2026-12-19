// Envoi des evenements de securite et d'audit vers un service de journalisation EXTERNE (lot N).
// Une compromission du serveur ou de la base ne doit pas permettre d'effacer les traces: une copie part
// aussitot ailleurs. Configuration: LOG_SINK_URL (https), LOG_SINK_TOKEN (jeton "Bearer", optionnel),
// LOG_SINK_HMAC_KEY (signe chaque envoi: en-tete X-Signature: sha256=..., optionnel), ENVIRONNEMENT.
// Les evenements sont regroupes (50 au plus, toutes les 5 secondes), jamais bloquants: si le service est
// injoignable, un seul nouvel essai puis abandon (le compteur "perdus" le montre dans /admin/api-usage... voir etat()).
// Aucun mot de passe, jeton ni corps de requete n'entre dans ces evenements (ils viennent de logSecurite).
const crypto = require("crypto");

const MAX_FILE = 1000;
const LOT = 50;
const file = [];
let minuteur = null;
let perdus = 0;
let envoyes = 0;
let enCours = false;

function urlOk(url) {
  if (/^https:\/\//i.test(url || "")) return true;
  // Pour les essais en local seulement
  return process.env.NODE_ENV !== "production" && /^http:\/\/(localhost|127\.0\.0\.1)[:/]/i.test(url || "");
}
function actif() {
  return urlOk(process.env.LOG_SINK_URL);
}

async function envoyerLot(lot) {
  const corps = JSON.stringify({ source: "analyseur-cotes", environnement: process.env.ENVIRONNEMENT || "prod", evenements: lot });
  const entetes = { "Content-Type": "application/json" };
  if (process.env.LOG_SINK_TOKEN) entetes.Authorization = `Bearer ${process.env.LOG_SINK_TOKEN}`;
  if (process.env.LOG_SINK_HMAC_KEY) entetes["X-Signature"] = "sha256=" + crypto.createHmac("sha256", process.env.LOG_SINK_HMAC_KEY).update(corps).digest("hex");
  const r = await fetch(process.env.LOG_SINK_URL, { method: "POST", headers: entetes, body: corps, signal: AbortSignal.timeout(5000) });
  if (!r.ok) throw new Error("statut " + r.status);
}

async function vider() {
  minuteur = null;
  if (enCours || !file.length) return;
  enCours = true;
  try {
    while (file.length) {
      const lot = file.splice(0, LOT);
      try {
        await envoyerLot(lot);
        envoyes += lot.length;
      } catch {
        await new Promise((r) => setTimeout(r, 2000));
        try {
          await envoyerLot(lot);
          envoyes += lot.length;
        } catch {
          perdus += lot.length;
        }
      }
    }
  } finally {
    enCours = false;
  }
}

function planifier(immediat) {
  if (minuteur) return;
  minuteur = setTimeout(vider, immediat ? 0 : 5000);
  minuteur.unref();
}

function envoyer(evenement) {
  if (!actif()) return;
  if (file.length >= MAX_FILE) {
    perdus++;
    return;
  }
  file.push(evenement);
  planifier(file.length >= LOT);
}

module.exports = { envoyer, actif, vider, etat: () => ({ actif: actif(), en_attente: file.length, envoyes, perdus }) };

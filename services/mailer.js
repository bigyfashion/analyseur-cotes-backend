// Envoi de courriels (recuperation de compte, notifications de securite) par SMTP.
// Variables: SMTP_HOST, SMTP_PORT (587 par defaut), SMTP_USER, SMTP_PASS, MAIL_FROM, et APP_URL
// (adresse du site, utilisee dans les liens). Tant qu'elles ne sont pas definies, rien n'est envoye:
// la recuperation par courriel reste inactive et le serveur le signale dans ses journaux.
// Aucun mot de passe ni jeton n'est ecrit dans les journaux.
const { alerter } = require("./alerts");
let transport = null;

function configure() {
  return !!(process.env.SMTP_HOST && process.env.MAIL_FROM);
}

function getTransport() {
  if (transport) return transport;
  const nodemailer = require("nodemailer");
  const port = parseInt(process.env.SMTP_PORT || "587", 10);
  transport = nodemailer.createTransport({
    host: process.env.SMTP_HOST,
    port,
    secure: port === 465,
    requireTLS: port !== 465, // refuse l'envoi en clair
    auth: process.env.SMTP_USER ? { user: process.env.SMTP_USER, pass: process.env.SMTP_PASS } : undefined,
    connectionTimeout: 10000,
    greetingTimeout: 10000,
    socketTimeout: 15000,
  });
  return transport;
}

function urlApp() {
  const base = process.env.APP_URL || (process.env.CORS_ORIGIN || "").split(",")[0].trim();
  return base.replace(/\/+$/, "");
}

let avertiPasConfigure = false;
async function envoyer({ to, subject, text }) {
  if (!configure()) {
    if (!avertiPasConfigure) {
      avertiPasConfigure = true;
      console.warn(JSON.stringify({ niveau: "ALERTE", event: "courriel_non_configure", message: "SMTP_HOST ou MAIL_FROM absent: aucun courriel n'est envoye (recuperation de compte inactive)." }));
    }
    return false;
  }
  try {
    await getTransport().sendMail({ from: process.env.MAIL_FROM, to, subject, text });
    return true;
  } catch (e) {
    console.error(JSON.stringify({ niveau: "ALERTE", event: "courriel_echec", message: String(e.message).slice(0, 200) }));
    alerter("courriel_echec", {}).catch(() => {});
    return false;
  }
}

const signature = "\n\n--\nAnalyseur de cotes de paris. Ceci est un message automatique, ne reponds pas.";

module.exports = {
  configure,
  envoyer,
  urlApp,
  courrielRecuperation(to, jeton) {
    const lien = `${urlApp()}/#recuperation=${jeton}`;
    return envoyer({
      to,
      subject: "Réinitialisation de ton mot de passe",
      text:
        `Bonjour,\n\nTu as demandé à réinitialiser ton mot de passe. Ouvre ce lien dans les 30 minutes (il ne sert qu'une fois):\n\n${lien}\n\n` +
        `Si tu n'es pas à l'origine de cette demande, ignore ce message: ton mot de passe actuel reste valide.${signature}`,
    });
  },
  courrielVerification(to, jeton) {
    const lien = `${urlApp()}/#verification=${jeton}`;
    return envoyer({
      to,
      subject: "Confirme ton adresse courriel",
      text:
        `Bonjour,\n\nPour terminer ton inscription, ouvre ce lien dans les 24 heures (il ne sert qu'une fois):\n\n${lien}\n\n` +
        `Si tu n'as pas demandé ce compte, ignore ce message: rien ne sera créé à ton nom.${signature}`,
    });
  },
  courrielCompteExistant(to) {
    return envoyer({
      to,
      subject: "Tu as déjà un compte",
      text:
        `Bonjour,\n\nQuelqu'un (peut-être toi) a tenté de créer un compte avec cette adresse, mais elle a déjà un compte.\n\n` +
        `Si c'était toi, connecte-toi, ou utilise « Mot de passe oublié ? » si tu as oublié ton mot de passe. Sinon, ignore ce message.${signature}`,
    });
  },
  courrielMotDePasseModifie(to) {
    return envoyer({
      to,
      subject: "Ton mot de passe a été modifié",
      text:
        `Bonjour,\n\nLe mot de passe de ton compte vient d'être modifié et toutes les sessions ouvertes ont été fermées.\n\n` +
        `Si ce n'est pas toi, réinitialise-le tout de suite avec « Mot de passe oublié ? » et contacte l'administrateur.${signature}`,
    });
  },
  courrielMfa(to, active) {
    return envoyer({
      to,
      subject: active ? "Double authentification activée" : "Double authentification désactivée",
      text:
        `Bonjour,\n\nLa double authentification de ton compte vient d'être ${active ? "activée" : "désactivée"}.\n\n` +
        `Si ce n'est pas toi, change ton mot de passe et contacte l'administrateur.${signature}`,
    });
  },
};

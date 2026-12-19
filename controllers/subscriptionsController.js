const db = require("../db");
const Subscription = require("../models/Subscription");
const AppSettings = require("../models/AppSettings");
const { getProvider, isProviderConfigured } = require("../services/payments/registry");

async function myActiveSubscription(req, res) {
  const sub = await Subscription.findActiveForUser(req.user.sub);
  return res.json({ subscription: sub || null });
}

async function listPlansPublic(req, res) {
  const plans = await db.all("SELECT periodicite, prix_cents, devise FROM subscription_plans ORDER BY id");
  const methods = await db.all(
    `SELECT code, actif FROM payment_methods WHERE actif = 1
     ORDER BY array_position(ARRAY['orange_money','mtn_mobile_money','carte_bancaire','paypal'], code)`
  );
  return res.json({
    plans,
    moyensDisponibles: methods.map((m) => m.code),
    paiementRequis: await AppSettings.paiementRequis(),
  });
}

// Cree l'abonnement en attente + tente d'initier le paiement chez le prestataire choisi.
// L'abonnement ne devient 'actif' qu'apres confirmation verifiee du webhook (voir paymentsController).
async function subscribe(req, res) {
  if (!(await AppSettings.paiementRequis())) {
    return res.status(409).json({
      error:
        "le paiement n'est pas requis actuellement: l'acces est deja accorde gratuitement a l'inscription. Voir /subscriptions/me.",
    });
  }
  const { periodicite, moyenPaiement } = req.body;
  if (!["hebdomadaire", "mensuelle", "trimestrielle"].includes(periodicite)) {
    return res.status(400).json({ error: "periodicite invalide" });
  }
  const method = await db.get("SELECT * FROM payment_methods WHERE code = $1", [moyenPaiement]);
  if (!method || !method.actif) {
    return res.status(400).json({ error: "moyen de paiement indisponible ou desactive par l'administration" });
  }
  if (!isProviderConfigured(moyenPaiement)) {
    return res.status(503).json({
      error: `${moyenPaiement}: module non configure (cles marchandes manquantes). Voir README.`,
    });
  }
  const plan = await db.get("SELECT * FROM subscription_plans WHERE periodicite = $1", [periodicite]);
  // Un tarif a 0 (valeur par defaut) ne doit jamais ouvrir un acces sans paiement.
  if (!plan || !(plan.prix_cents > 0)) {
    return res.status(409).json({ error: "tarif non defini pour cette periodicite: contacte l'administration" });
  }
  const sub = await Subscription.create(req.user.sub, periodicite);
  try {
    const provider = getProvider(moyenPaiement);
    const result = await provider.initiatePayment({
      subscriptionId: sub.id,
      amountCents: plan.prix_cents,
      currency: plan.devise,
    });
    await db.query(
      `INSERT INTO payment_transactions (subscription_id, moyen_paiement, montant_cents, devise, statut)
       VALUES ($1, $2, $3, $4, 'initie')`,
      [sub.id, moyenPaiement, plan.prix_cents, plan.devise]
    );
    return res.status(202).json({ subscription: sub, paiement: result });
  } catch (e) {
    return res.status(503).json({ error: e.message, subscription: sub });
  }
}

module.exports = { myActiveSubscription, listPlansPublic, subscribe };

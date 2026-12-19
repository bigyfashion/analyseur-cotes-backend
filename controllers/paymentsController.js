const db = require("../db");
const Subscription = require("../models/Subscription");
const { getProvider } = require("../services/payments/registry");

// Point d'entree unique des webhooks des 4 prestataires: /api/v1/payments/:provider/webhook
// Exigence de securite (EB section 5): AUCUNE activation d'acces sans verification de
// signature reussie. Un appel non signe ou mal signe ne debloque jamais un abonnement,
// meme s'il contient un subscriptionId et un statut "confirme" plausibles.
async function handleWebhook(req, res) {
  const { provider: code } = req.params;
  let provider;
  try {
    provider = getProvider(code);
  } catch {
    return res.status(404).json({ error: "prestataire inconnu" });
  }

  const rawBody = req.rawBody || JSON.stringify(req.body || {});
  const signatureValide = provider.verifyWebhookSignature(rawBody, req.headers);

  if (!signatureValide) {
    // Journalise sans jamais activer quoi que ce soit
    console.warn(`Webhook ${code} rejete: signature absente ou invalide.`);
    return res.status(401).json({ error: "signature de webhook invalide" });
  }

  // A partir d'ici seulement, la confirmation est fiable. Le mapping exact du payload
  // (quels champs contiennent subscriptionId / statut) depend du format reel de chaque
  // prestataire et reste a completer une fois l'integration branchee sur de vraies cles.
  const { subscriptionId, statut, referenceTransaction } = req.body || {};
  if (!Number.isInteger(subscriptionId) || subscriptionId < 1) {
    return res.status(400).json({ error: "subscriptionId manquant ou invalide dans le webhook" });
  }

  // Le webhook doit correspondre a une transaction que NOUS avons initiee chez ce prestataire,
  // et un meme webhook rejoue ne reactive rien une deuxieme fois.
  const transaction = await db.get(
    `SELECT id, statut FROM payment_transactions
     WHERE subscription_id = $1 AND moyen_paiement = $2 ORDER BY id DESC LIMIT 1`,
    [subscriptionId, code]
  );
  if (!transaction) return res.status(404).json({ error: "aucune transaction initiee pour cet abonnement" });
  if (transaction.statut !== "initie") return res.json({ recu: true, deja_traite: true });

  // Met a jour la transaction la plus recente de cet abonnement chez ce prestataire.
  await db.query(
    `UPDATE payment_transactions
     SET statut = $1, reference_prestataire = $2, webhook_verifie = 1
     WHERE id = (
       SELECT id FROM payment_transactions
       WHERE subscription_id = $3 AND moyen_paiement = $4
       ORDER BY id DESC LIMIT 1
     )`,
    [statut === "confirme" ? "confirme" : "echec", referenceTransaction || null, subscriptionId, code]
  );

  if (statut === "confirme") {
    await Subscription.activate(subscriptionId);
  } else {
    await Subscription.markFailed(subscriptionId);
  }

  return res.json({ recu: true });
}

module.exports = { handleWebhook };

const { requireEnv } = require("./_helpers");

// Variables attendues une fois le compte PayPal Business obtenu:
// PAYPAL_CLIENT_ID, PAYPAL_CLIENT_SECRET, PAYPAL_WEBHOOK_ID
const REQUIRED = ["PAYPAL_CLIENT_ID", "PAYPAL_CLIENT_SECRET"];

module.exports = {
  code: "paypal",

  isConfigured() {
    return requireEnv(REQUIRED);
  },

  async initiatePayment({ subscriptionId, amountCents, currency }) {
    if (!this.isConfigured()) {
      throw new Error(
        "paypal: non configure. Compte PayPal Business requis avant toute integration reelle; PayPal restreint les activites de pronostics sportifs contre paiement, verifie ton eligibilite aupres de PayPal avant d'activer ce module."
      );
    }
    // TODO (une fois les cles obtenues): utiliser le SDK officiel PayPal (Orders/Subscriptions API).
    throw new Error("paypal: integration reelle non implementee (stub V26).");
  },

  // PayPal exige sa propre verification (appel a /v1/notifications/verify-webhook-signature).
  // Tant qu'elle n'est pas branchee, TOUT webhook PayPal est refuse: l'identifiant de webhook
  // n'est pas un secret et ne doit jamais servir de cle de signature.
  verifyWebhookSignature() {
    return false;
  },
};

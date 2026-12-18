const express = require("express");
const router = express.Router();

const auth = require("../controllers/authController");
const subs = require("../controllers/subscriptionsController");
const coupons = require("../controllers/couponsController");
const admin = require("../controllers/adminController");
const payments = require("../controllers/paymentsController");
const setup = require("../controllers/setupController");
const { requireAuth, requireRole } = require("../middleware/auth");

// Les controleurs interrogent Postgres de facon asynchrone: une erreur de base est
// renvoyee au gestionnaire d'erreurs generique de server.js (500 "erreur interne").
const a = (fn) => (req, res, next) => Promise.resolve(fn(req, res, next)).catch(next);

// --- Authentification (module 1f) ---
router.post("/auth/register", a(auth.register));
router.post("/auth/login", a(auth.login));
router.post("/auth/refresh", a(auth.refresh));

// --- Reinitialisation d'un mot de passe par le proprietaire (en-tete x-setup-token) ---
router.post("/setup/reset-password", a(setup.resetPassword));

// --- Abonnement (module 1f) ---
router.get("/subscriptions/plans", a(subs.listPlansPublic));
router.get("/subscriptions/me", requireAuth, a(subs.myActiveSubscription));
router.post("/subscriptions/subscribe", requireAuth, a(subs.subscribe));

// --- Coupons et performance (modules 1c, 1g) ---
router.get("/coupons/today", requireAuth, a(coupons.listTodaysCoupons));
router.get("/coupons/performance", a(coupons.performanceHistory)); // public, volontairement
// Publication et enregistrement de resultat: reserves a l'administration ou a un job interne.
// AUCUNE route PUT/PATCH/DELETE n'existe sur /coupons: c'est ce qui rend l'historique infalsifiable.
router.post("/coupons", requireAuth, requireRole("administrateur"), a(coupons.publishCoupon));
router.post(
  "/coupons/result",
  requireAuth,
  requireRole("administrateur"),
  a(coupons.recordResult)
);

// --- Administration (module 1h) ---
router.get("/admin/plans", requireAuth, requireRole("administrateur"), a(admin.listPlans));
router.put(
  "/admin/plans",
  requireAuth,
  requireRole("administrateur"),
  a(admin.setPlanPrice)
);
router.get(
  "/admin/payment-methods",
  requireAuth,
  requireRole("administrateur"),
  a(admin.listPaymentMethods)
);
router.put(
  "/admin/payment-methods",
  requireAuth,
  requireRole("administrateur"),
  a(admin.setPaymentMethodActive)
);
router.get(
  "/admin/subscribers",
  requireAuth,
  requireRole("administrateur"),
  a(admin.listSubscribers)
);
router.get("/admin/audit-log", requireAuth, requireRole("administrateur"), a(admin.auditLog));
router.get("/admin/settings", requireAuth, requireRole("administrateur"), a(admin.getSettings));
router.put("/admin/settings", requireAuth, requireRole("administrateur"), a(admin.setSettings));

// --- Passerelles de paiement (module 1i) ---
// Point d'entree unique des webhooks des 4 prestataires. Non protege par JWT (les
// prestataires externes n'en ont pas): protege par verification de signature a
// l'interieur du controleur, avant toute activation d'acces.
router.post("/payments/:provider/webhook", a(payments.handleWebhook));

module.exports = router;

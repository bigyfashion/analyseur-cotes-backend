const express = require("express");
const router = express.Router();

const auth = require("../controllers/authController");
const subs = require("../controllers/subscriptionsController");
const coupons = require("../controllers/couponsController");
const admin = require("../controllers/adminController");
const payments = require("../controllers/paymentsController");
const setup = require("../controllers/setupController");
const account = require("../controllers/accountController");
const odds = require("../controllers/oddsController");
const { requireAuth, requireRole, exigerMfaAdmin } = require("../middleware/auth");
const limits = require("../middleware/limits");
const { validate, estTexte, courriel, courrielSouple, motDePasse, body, param } = require("../middleware/validate");

// Les controleurs interrogent Postgres de facon asynchrone: une erreur de base est
// renvoyee au gestionnaire d'erreurs generique de server.js (500 "erreur interne").
const a = (fn) => (req, res, next) => Promise.resolve(fn(req, res, next)).catch(next);

const admOnly = [requireAuth, requireRole("administrateur"), exigerMfaAdmin];
const PERIODICITES = ["hebdomadaire", "mensuelle", "trimestrielle"];
const MOYENS = ["orange_money", "mtn_mobile_money", "carte_bancaire", "paypal"];

// --- Authentification ---
router.post("/auth/register", limits.inscription, validate([courriel(), motDePasse()]), a(auth.register));
router.post(
  "/auth/login",
  limits.connexionIp,
  validate([courrielSouple(), estTexte("password", { min: 1, max: 200 })]),
  limits.connexionCompte,
  a(auth.login)
);
router.post("/auth/verify-email", limits.verificationIp, validate([estTexte("token", { min: 20, max: 200 })]), a(account.verifierCourriel));
router.post("/auth/resend-verification", limits.renvoiVerificationIp, validate([courrielSouple()]), limits.renvoiVerificationCourriel, a(account.renvoyerVerification));
router.post("/auth/refresh", limits.renouvellement, validate([estTexte("refreshToken", { min: 20, max: 2000 })]), a(auth.refresh));
router.post("/auth/logout", requireAuth, a(auth.logout));

// --- Securite du compte: recuperation par courriel, mot de passe, double authentification ---
router.post("/auth/forgot-password", limits.recuperationIp, validate([courrielSouple()]), limits.recuperationCourriel, a(account.forgotPassword));
router.post(
  "/auth/reset-password",
  limits.reinitialisationIp,
  validate([estTexte("token", { min: 20, max: 200 }), motDePasse("newPassword"), body("mfaCode").optional().isString().isLength({ max: 20 }).withMessage("code invalide")]),
  a(account.resetPasswordAvecJeton)
);
router.post(
  "/auth/change-password",
  limits.compteSensible,
  requireAuth,
  validate([estTexte("currentPassword", { min: 1, max: 200 }), motDePasse("newPassword")]),
  a(account.changePassword)
);
router.post("/auth/mfa/setup", limits.compteSensible, requireAuth, a(account.mfaSetup));
router.post("/auth/mfa/activate", limits.compteSensible, requireAuth, validate([estTexte("code", { min: 6, max: 6 })]), a(account.mfaActivate));
router.post(
  "/auth/mfa/verify",
  limits.mfaIp,
  validate([estTexte("mfaToken", { min: 20, max: 2000 }), estTexte("code", { min: 6, max: 20 })]),
  limits.mfaCompte,
  a(account.mfaVerify)
);
router.post(
  "/auth/mfa/disable",
  limits.compteSensible,
  requireAuth,
  validate([estTexte("password", { min: 1, max: 200 }), estTexte("code", { min: 6, max: 20 })]),
  a(account.mfaDisable)
);

// --- Reinitialisation d'un mot de passe par le proprietaire (en-tete x-setup-token) ---
router.post(
  "/setup/reset-password",
  limits.setupIp,
  limits.setupGlobal,
  validate([courrielSouple(), motDePasse("newPassword")]),
  a(setup.resetPassword)
);

// --- Abonnement ---
router.get("/subscriptions/plans", a(subs.listPlansPublic));
router.get("/subscriptions/me", requireAuth, a(subs.myActiveSubscription));
router.post(
  "/subscriptions/subscribe",
  requireAuth,
  validate([body("periodicite").isIn(PERIODICITES).withMessage("periodicite invalide"), body("moyenPaiement").isIn(MOYENS).withMessage("moyen de paiement invalide")]),
  a(subs.subscribe)
);

// --- Coupons et performance ---
router.get("/coupons/today", requireAuth, a(coupons.listTodaysCoupons));
router.get("/coupons/performance", a(coupons.performanceHistory)); // public, detail masque tant que le coupon n'est pas regle
// Publication et enregistrement de resultat: reserves a l'administration ou a un job interne.
// AUCUNE route PUT/PATCH/DELETE n'existe sur /coupons: c'est ce qui rend l'historique infalsifiable.
router.post(
  "/coupons",
  ...admOnly,
  validate([
    body("palierCote").isIn([4, 5, 10, 20]).withMessage("palier invalide (4, 5, 10 ou 20)"),
    body("coteCombinee").isFloat({ min: 1.01, max: 100000 }).withMessage("cote combinee invalide"),
    body("probabiliteCombinee").isFloat({ gt: 0, max: 1 }).withMessage("probabilite entre 0 et 1"),
    body("selections").isArray({ min: 1, max: 30 }).withMessage("1 a 30 selections"),
    body("selections.*").isObject().withMessage("selection invalide"),
    body("cotesSnapshot")
      .optional()
      .custom((v) => v !== null && typeof v === "object" && JSON.stringify(v).length <= 8000)
      .withMessage("cotesSnapshot: objet ou liste de 8000 caracteres maximum"),
    body("premierCoupEnvoi")
      .isString()
      .bail()
      .custom((v) => !Number.isNaN(new Date(v).getTime()) && new Date(v).getTime() > Date.now())
      .withMessage("date invalide ou deja passee (un coupon se publie avant le coup d'envoi)"),
  ]),
  a(coupons.publishCoupon)
);
router.post(
  "/coupons/result",
  ...admOnly,
  validate([body("couponId").isInt({ min: 1 }).withMessage("couponId invalide"), body("gagne").isBoolean({ strict: true }).withMessage("gagne doit etre vrai ou faux")]),
  a(coupons.recordResult)
);

// Relais serveur des cotes (desactive tant que ODDS_PROXY_ENABLED n'est pas "true"): voir docs/ARCHITECTURE_ODDS_API.md
router.get("/odds-config", odds.configPublique);
router.get("/odds/*", limits.relaisCotes, requireAuth, a(odds.relais));

// --- Administration ---
router.get("/admin/users", ...admOnly, a(admin.listUsers));
router.put(
  "/admin/users/:id/role",
  limits.adminSensible,
  ...admOnly,
  validate([param("id").isInt({ min: 1 }).withMessage("id invalide"), body("role").isIn(["visiteur", "abonne", "administrateur"]).withMessage("role invalide")]),
  a(admin.setUserRole)
);
router.put(
  "/admin/users/:id/status",
  limits.adminSensible,
  ...admOnly,
  validate([param("id").isInt({ min: 1 }).withMessage("id invalide"), body("statut").isIn(["actif", "suspendu"]).withMessage("statut invalide")]),
  a(admin.setUserStatus)
);
router.post(
  "/admin/users/:id/essai",
  limits.adminSensible,
  ...admOnly,
  validate([param("id").isInt({ min: 1 }).withMessage("id invalide"), body("jours").isInt({ min: 1, max: 30 }).withMessage("jours: entier de 1 a 30")]),
  a(admin.accorderEssai)
);
router.post("/admin/subscriptions/:id/annuler", limits.adminSensible, ...admOnly, validate([param("id").isInt({ min: 1 }).withMessage("id invalide")]), a(admin.annulerAbonnement));
router.post("/admin/subscriptions/:id/rembourser", limits.adminSensible, ...admOnly, validate([param("id").isInt({ min: 1 }).withMessage("id invalide")]), a(admin.rembourserAbonnement));
router.post(
  "/admin/coupons/:id/rectification",
  limits.adminSensible,
  ...admOnly,
  validate([
    param("id").isInt({ min: 1 }).withMessage("id invalide"),
    body("gagne").isBoolean({ strict: true }).withMessage("gagne doit etre vrai ou faux"),
    body("motif").isString().bail().trim().isLength({ min: 10, max: 500 }).withMessage("motif obligatoire (10 a 500 caracteres)"),
  ]),
  a(admin.rectifierResultat)
);
router.get("/admin/coupons/:id/trace", ...admOnly, validate([param("id").isInt({ min: 1 }).withMessage("id invalide")]), a(admin.traceCoupon));
router.get("/admin/api-usage", ...admOnly, a(admin.usageApi));
router.put(
  "/admin/api-limits",
  limits.adminSensible,
  ...admOnly,
  validate([
    body("quotaJourUtilisateur").optional().isInt({ min: 0, max: 100000 }).withMessage("0 a 100000"),
    body("budgetMensuel").optional().isInt({ min: 0, max: 10000000 }).withMessage("0 a 10000000"),
    body("alertePourcent").optional().isInt({ min: 1, max: 99 }).withMessage("1 a 99"),
  ]),
  a(admin.setLimitesApi)
);
router.post("/admin/alerts/test", limits.adminSensible, ...admOnly, a(admin.testerAlerte));
router.get("/admin/plans", ...admOnly, a(admin.listPlans));
router.put(
  "/admin/plans",
  ...admOnly,
  validate([body("periodicite").isIn(PERIODICITES).withMessage("periodicite invalide"), body("prixCents").isInt({ min: 0, max: 1000000 }).withMessage("prixCents: entier entre 0 et 1000000")]),
  a(admin.setPlanPrice)
);
router.get("/admin/payment-methods", ...admOnly, a(admin.listPaymentMethods));
router.put(
  "/admin/payment-methods",
  ...admOnly,
  validate([body("code").isIn(MOYENS).withMessage("moyen de paiement invalide"), body("actif").isBoolean({ strict: true }).withMessage("actif doit etre vrai ou faux")]),
  a(admin.setPaymentMethodActive)
);
router.get("/admin/subscribers", ...admOnly, a(admin.listSubscribers));
router.get("/admin/audit-log", ...admOnly, a(admin.auditLog));
router.get("/admin/security-log", ...admOnly, a(admin.securityLog));
router.get("/admin/settings", ...admOnly, a(admin.getSettings));
router.put(
  "/admin/settings",
  ...admOnly,
  validate([body("paiementRequis").isBoolean({ strict: true }).withMessage("paiementRequis doit etre vrai ou faux")]),
  a(admin.setSettings)
);

// --- Passerelles de paiement ---
// Point d'entree unique des webhooks des 4 prestataires. Non protege par JWT (les
// prestataires externes n'en ont pas): protege par verification de signature a
// l'interieur du controleur, avant toute activation d'acces.
router.post("/payments/:provider/webhook", limits.webhooks, a(payments.handleWebhook));

module.exports = router;

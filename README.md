# Backend V26 · Analyseur de cotes de paris

Backend MVC (comptes, abonnement, historique de performance infalsifiable,
administration des tarifs, quatre passerelles de paiement) pour l'application
existante. Ce backend est **testé et fonctionnel** pour tout ce qui ne touche
pas à de l'argent réel. Les quatre passerelles de paiement sont **des modules
réels mais délibérément non fonctionnels** (stubs) tant que les identifiants
marchands réels ne sont pas fournis — voir la section "Ce qui reste à faire"
ci-dessous avant toute mise en production.

## Mode actuel : inscription sans paiement

Tant qu'aucun fournisseur de paiement n'est réellement branché, l'application
tourne en **mode d'accès gratuit** : `paiement_requis = false` par défaut.
Conséquence concrète, testée :

- L'inscription (`POST /auth/register`) accorde immédiatement un abonnement
  **actif** (365 jours), sans passer par aucune passerelle. La réponse inclut
  directement `accessToken` et `refreshToken` : plus besoin d'un appel de
  connexion séparé juste après.
- Chaque abonnement ainsi accordé porte `origine: "gratuit_sans_paiement"`
  dans la base — jamais confondu avec un vrai paiement confirmé
  (`origine: "paiement"`, réservé aux abonnements activés par un webhook
  signé). L'historique reste honnête sur ce qui s'est réellement passé.
- `GET /subscriptions/plans` expose `paiementRequis: false` pour qu'un futur
  frontend sache ne pas afficher de formulaire de paiement.

### Réactiver le paiement plus tard

Une fois un fournisseur réellement approuvé (voir section précédente) :

```bash
curl -X PUT https://ton-service.onrender.com/api/v1/admin/settings \
  -H "Authorization: Bearer <jeton admin>" \
  -H "Content-Type: application/json" \
  -d '{"paiementRequis": true}'
```

Aucun redéploiement requis. À partir de ce moment, les nouvelles inscriptions
ne reçoivent plus d'accès gratuit automatique et doivent passer par
`POST /subscriptions/subscribe` comme prévu dans le flux payant.

## Déploiement sans accès Shell (ex. palier gratuit Render)

Le Shell n'est pas inclus sur le palier gratuit de plusieurs hébergeurs. Ce
backend est conçu pour ne jamais en avoir besoin :

- **Le schéma de base de données s'initialise automatiquement** à chaque
  démarrage du serveur (`initSchema()` appelé en tête de `server.js`,
  idempotent — sans risque de le relancer).
- **Le premier compte administrateur se crée en ligne de commande**, jamais par
  une route web (il n'existe volontairement aucun moyen de devenir
  administrateur depuis l'API). Depuis un ordinateur, avec `DATABASE_URL` de la
  base Postgres :

  ```bash
  DATABASE_URL="postgres://..." node scripts/create-admin.js "toi@exemple.com" "un-mot-de-passe-solide"
  ```

  (10 caractères minimum, 72 octets maximum.)

### Variables d'environnement obligatoires

| Variable | Rôle |
|---|---|
| `DATABASE_URL` | Adresse de la base Postgres |
| `JWT_SECRET` | Signature des jetons. **32 caractères minimum, sinon le serveur refuse de démarrer.** |
| `SETUP_TOKEN` | Réinitialisation de mot de passe par le propriétaire. 32 caractères minimum recommandés (avertissement au démarrage sinon). |
| `CORS_ORIGIN` | Adresse(s) du site autorisé(es) à appeler l'API, séparées par des virgules, par exemple `https://analyseur-cotes-de-paris.netlify.app`. Sans cette variable, aucun site tiers n'est autorisé. |

### Sécurité (v26.3.2)

- Jetons : accès 15 minutes, renouvellement 7 jours **à usage unique** (rotation).
  Un jeton de renouvellement réutilisé coupe toutes les sessions du compte. Le
  rôle est relu en base à chaque requête. Changer ou réinitialiser un mot de
  passe coupe toutes les sessions. `POST /auth/logout` déconnecte de partout.
- Limites de débit : 300 requêtes / 15 min par IP ; connexion : 10 / 15 min par IP
  et 20 échecs / 15 min par compte ; inscription : 10 / heure par IP ;
  réinitialisation par jeton : 5 / 15 min par IP et 20 / heure au total.
- Entrées validées sur chaque route (réponse 400 si mal formé) ; corps JSON limité
  à 20 Ko, sans compression.
- Journal de sécurité : lignes JSON `SECURITE` et `ALERTE` dans les journaux Render
  et table `security_log` (90 jours), lisible par l'administrateur sur
  `GET /admin/security-log`.

### Mot de passe oublié (réinitialisation par le propriétaire)

`POST /api/v1/setup/reset-password`, protégé par le même `SETUP_TOKEN`
(en-tête `x-setup-token`), fixe un nouveau mot de passe pour un compte
existant. Aucun courriel ni service externe : l'abonné contacte le
propriétaire, qui le fait depuis l'écran caché de l'application
(adresse du site suivie de `#reinitialiser`). Limité à 5 essais par
15 minutes par adresse IP et 20 par heure au total. Chaque usage est journalisé
et toutes les sessions du compte sont coupées. Le rôle et l'abonnement du
compte ne changent pas.

```bash
curl -X POST https://ton-service.onrender.com/api/v1/setup/reset-password \
  -H "Content-Type: application/json" \
  -H "x-setup-token: <la valeur de SETUP_TOKEN>" \
  -d '{"email":"abonne@exemple.com","newPassword":"nouveau-mot-de-passe"}'
```

### Base de données : Postgres

Les comptes, abonnements et coupons sont dans une base **Postgres** (variable
`DATABASE_URL`), et non plus dans un fichier SQLite. Le disque du service
gratuit Render est remis à zéro à chaque redéploiement et à chaque réveil :
avec SQLite, les comptes disparaissaient ; avec Postgres, ils restent.

- Sur Render, créer une base Postgres dans la **même région** que le service
  web, puis copier son « Internal Database URL » dans la variable
  `DATABASE_URL` du service web.
- Le schéma se crée tout seul au premier démarrage (`db/schema.sql`,
  idempotent, n'efface jamais de données).
- Attention : la base Postgres **gratuite** de Render expire 30 jours après sa
  création (voir la documentation de Render). Passer à une offre payante avant
  cette date pour garder les données.

## Ce qui est réel et testé aujourd'hui

- Inscription, connexion, mots de passe hachés (bcrypt), jetons JWT à durée de
  vie courte (15 min) + rafraîchissement (7 jours).
- Contrôle d'accès par rôle (`visiteur` / `abonne` / `administrateur`) **vérifié
  côté serveur** sur chaque route, pas seulement côté interface.
- Panneau d'administration (API) : tarifs par périodicité, activation des
  moyens de paiement — **un administrateur ne peut pas activer un moyen de
  paiement dont les clés API réelles sont absentes**, même s'il le demande.
  Testé.
- Historique de performance des coupons **infalsifiable** : aucune route
  `PUT`/`PATCH`/`DELETE` n'existe sur les coupons ou leurs résultats. Un
  coupon est horodaté avant le coup d'envoi ; un résultat ne peut être
  enregistré qu'une seule fois. Testé.
- Réception des webhooks de paiement avec **vérification de signature
  HMAC réelle** : sans secret configuré, un webhook non signé est rejeté
  (401) et n'active jamais d'abonnement. Testé.
- Sécurité de base : HTTPS forcé en production, en-têtes `helmet`, limitation
  de débit (en particulier sur `/auth/login`), gestion d'erreurs qui ne fuite
  jamais de stack trace.
- Architecture MVC : `models/` (accès données), `controllers/` (logique
  métier), `routes/api-v1.js` (API versionnée) — le frontend (existant, en
  `pwa/`, ou un futur frontend abonné/admin) consomme cette API séparément.

## Ce qui reste à faire avant un lancement réel (dans cet ordre)

1. **Confirmer un fournisseur pour la carte bancaire.** Stripe et PayPal
   classent le pronostic sportif contre paiement dans leur politique jeux
   d'argent (restreint ou interdit selon les cas) — vérifié dans leurs
   conditions publiques. Il faut soit obtenir une approbation écrite
   explicite de l'un d'eux, soit passer par un processeur spécialisé
   "high-risk". Sans ça, `carte_bancaire` et `paypal` resteront non
   configurables.
2. **Vérifier la réglementation applicable** dans chaque marché visé (Québec :
   RACJ pour la publicité sur les jeux d'argent ; chaque pays visé par Orange
   Money / MTN Mobile Money a son propre régime sur les paris sportifs).
   Ceci dépasse ce que du code peut résoudre.
3. **Obtenir les contrats marchands et clés API réelles** pour Orange Money,
   MTN Mobile Money, le processeur CB retenu, et un compte PayPal Business.
   Renseigner ces clés dans `.env` (voir `.env.example`) : chaque module se
   configure automatiquement dès que ses variables sont présentes, sans
   toucher au code.
4. **Choisir une infrastructure d'hébergement pour ce backend.** Ce n'est pas
   un site statique : il faut un service qui exécute du code Node en continu
   avec une base de données persistante. Options courantes : Render, Railway
   ou Fly.io avec une base Postgres managée (le backend utilise déjà Postgres
   via `DATABASE_URL`).
5. Compléter le `TODO` dans chaque fichier de `services/payments/*.js` avec
   le véritable appel à l'API/SDK officiel du prestataire, une fois ses clés
   en main.

## Démarrage local

```bash
npm install
cp .env.example .env        # puis remplir DATABASE_URL et JWT_SECRET (32 caractères minimum)
DATABASE_URL=postgres://... npm run init-db   # crée le schéma dans Postgres
node scripts/create-admin.js "admin@exemple.com" "mot-de-passe-solide"
npm start                   # API sur http://localhost:3001
```

## Aperçu des routes (`/api/v1`)

| Route | Méthode | Accès | Rôle |
|---|---|---|---|
| `/auth/register`, `/auth/login`, `/auth/refresh` | POST | public | — |
| `/auth/logout` | POST | connecté | — |
| `/subscriptions/plans` | GET | public | — |
| `/subscriptions/me`, `/subscriptions/subscribe` | GET/POST | connecté | abonné |
| `/coupons/today` | GET | connecté | abonné actif |
| `/coupons/performance` | GET | **public** (détail des sélections masqué tant que le coupon n'est pas réglé) | — |
| `/coupons`, `/coupons/result` | POST | connecté | administrateur |
| `/admin/plans`, `/admin/payment-methods`, `/admin/subscribers`, `/admin/audit-log`, `/admin/security-log`, `/admin/settings` | GET/PUT | connecté | administrateur |
| `/payments/:provider/webhook` | POST | signature vérifiée (pas de JWT) | — |

## Ce que ce backend ne fait jamais

- Ne stocke aucune donnée de paiement brute (numéro de carte, identifiant
  mobile money) — seules les références de transaction renvoyées par chaque
  prestataire sont conservées.
- Ne se connecte à aucun compte bet365 / betpawa / 1xbet et ne place aucune
  mise — cette limite, posée depuis la toute première version de l'outil,
  reste inchangée.
- Ne modifie ni ne supprime jamais un coupon publié ou un résultat enregistré.
- N'active jamais un moyen de paiement ni un abonnement sans vérification
  réelle (clés présentes, signature de webhook valide).


## Phase 2 securite (26.4.0)
Nouveautes: recuperation de compte par courriel (jeton aleatoire, usage unique, 30 min), notification de changement de mot de passe,
changement de mot de passe, double authentification TOTP (obligatoire pour les routes admin avec `ADMIN_MFA_REQUIRED=true`), suspension de comptes
et changement de role avec effet immediat, limites de debit en base (survivent aux redemarrages), `Cache-Control: no-store` sur l'API, coupons non modifiables
(declencheurs + empreinte), diagnostic de demarrage (chiffrement et certificat de la base, privileges du compte), alertes par webhook, sauvegarde/restauration.
Voir `docs/` (ROLLBACK, MOINDRE_PRIVILEGE, LIMITES_DE_DEBIT, ARCHITECTURE_ODDS_API, COOKIES_CORS_CSRF) et `.env.example` pour les variables.
Scripts: `scripts/backup.sh`, `scripts/restore-test.sh`, `scripts/reset-mfa.js`, `scripts/reset-password.js`, `npm run init-db`.

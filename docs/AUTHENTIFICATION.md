# Authentification: procedures (serveur 26.5.0)

## 1. Verification obligatoire du courriel
Active seulement si `EMAIL_VERIFICATION_REQUIRED=true` ET SMTP configure (sinon: inactive, avertissement au demarrage).
- Inscription: reponse neutre 202, identique pour une adresse nouvelle ou deja connue (plus de divulgation par le 409).
  Une adresse deja inscrite recoit un courriel "tu as deja un compte".
- Lien a usage unique, 24 h, jeton de 256 bits stocke sous forme d'empreinte SHA-256. Renvoi controle: 120 s entre deux envois, 5 par jour.
- Comptes non verifies: connexion refusee (403 `courriel_non_verifie`), jamais pour les administrateurs.
- Comptes en attente non verifies depuis plus de 7 jours, crees par inscription et sans donnee liees: purges automatiquement.
### Transition des comptes existants (sans blocage)
1. `node scripts/exiger-verification.js --simuler` (aucune ecriture: liste ce qui serait demande).
2. `node scripts/exiger-verification.js --depuis-jours 30` ou `--tous` (jamais les administrateurs): les comptes vises ne sont pas supprimes;
   a leur prochaine connexion (mot de passe correct) ils recoivent `courriel_non_verifie` et peuvent demander un lien (renvoi controle).
   `--annuler` les remet "verifies".
3. Par defaut la migration 002 reprend tous les comptes existants comme verifies (`courriel_verifie_via = 'ancien_compte'`): rien ne change pour eux
   tant que l'etape 2 n'est pas lancee, et elle ne doit l'etre qu'une fois SMTP valide.

## 2. Mots de passe de plus de 72 octets (ancien format)
bcrypt ignore tout apres 72 octets. Les comptes existants dont le mot de passe depasse 72 octets sont marques (`mdp_ancien_format`)
par la migration. A la connexion, le mot de passe est accepte pour ces comptes seulement, mais la session est restreinte (`rn`):
seuls `change-password` et `logout` fonctionnent, et le site demande un nouveau mot de passe. Aucun blocage sans recuperation:
la recuperation par courriel et le SETUP_TOKEN fonctionnent aussi. Cloture: `node scripts/cloturer-transition-mdp.js --simuler` puis `--confirmer` (ensuite ces comptes passent par "Mot de passe oublie").
Le niveau de protection des mots de passe n'est jamais abaisse automatiquement (cout 12 minimum).

## 3. Retrait du SETUP_TOKEN
Preconditions verifiees par `node scripts/pret-retrait-setup-token.js` (code 2 `PAS ENCORE` tant qu'elles ne sont pas toutes remplies):
courriel configure, tous les administrateurs actifs avec 2e facteur et codes de secours non utilises, une recuperation de compte par courriel deja reussie,
au moins deux administrateurs actifs (ou maitrise de `reset-password.js` et `reset-mfa.js`). Puis, avec autorisation: `SETUP_DESACTIVE=true` (la route repond 404), puis supprimer la variable SETUP_TOKEN.
Reprise d'urgence ensuite: `node scripts/reset-password.js` et `scripts/reset-mfa.js` depuis la console Render (acces proprietaire).

## 4. Activation obligatoire du 2e facteur administrateur
1. Chaque administrateur: Compte > Securite > activer le 2e facteur, noter les 8 codes de secours hors ligne.
2. Verifier: `GET /admin/users` montre le 2e facteur actif pour chaque administrateur.
3. Seulement ensuite `ADMIN_MFA_REQUIRED=true` (un administrateur sans 2e facteur ne peut plus que le configurer).
Si un administrateur est bloque: `node scripts/reset-mfa.js <courriel>` depuis la console.

## 5. Protection des secrets du 2e facteur
Secret TOTP chiffre au repos (AES-256-GCM, cle `MFA_ENCRYPTION_KEY`; avec une mauvaise cle: 401, jamais 500). Codes de secours:
empreinte HMAC-SHA256 avec cle (prefixe `h1:`); les anciens codes (SHA-256) restent acceptes. Aucun secret dans les journaux ni les courriels (teste).

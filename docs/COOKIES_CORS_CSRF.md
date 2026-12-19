# Evaluation: jetons en cookies HttpOnly/Secure/SameSite (non implemente)

## Etat actuel
Jetons dans `localStorage`, envoyes dans l'en-tete `Authorization: Bearer`. Pas de cookie, donc pas de CSRF possible
(le navigateur n'ajoute jamais le jeton tout seul). Risque: un script injecte (XSS) peut lire les jetons. Mitigations en place:
echappement systematique, CSP sans script integre (v26.13), jetons d'acces de 15 min, renouvellement a usage unique avec detection de vol.

## Ce que changerait un cookie HttpOnly
- Avantage: un XSS ne pourrait plus LIRE le jeton (mais pourrait toujours agir au nom de l'utilisateur pendant sa visite).
- Cout 1, domaines differents: le site est sur `netlify.app` et l'API sur `onrender.com`, deux domaines "sites" differents. Un cookie de l'API
  serait un cookie tiers: bloque par defaut par Safari (ITP) et de plus en plus par Chrome/Firefox. Il faudrait `SameSite=None; Secure` + partitionnement (CHIPS),
  fragile. La vraie solution: un domaine personnalise commun (ex. `app.exemple.com` et `api.exemple.com`, cookie `Domain=exemple.com`, `SameSite=Lax`).
- Cout 2, CSRF: avec des cookies, toute route qui modifie des donnees devient attaquable depuis un autre site. Il faudrait un jeton anti-CSRF
  (double soumission) ou `SameSite=Strict`, la verification stricte de l'en-tete `Origin` sur les POST/PUT, et CORS avec `credentials: true` (origines exactes, jamais `*`).
- Cout 3: le proxy Netlify (`/api/*` -> Render) rendrait les cookies "meme site" mais le delai maximal du proxy Netlify (environ 26 s) est inferieur au reveil du service gratuit Render (jusqu'a 60 s).

## Recommandation
Ne pas migrer maintenant. A faire seulement apres l'achat d'un nom de domaine et le passage a un service Render non endormi (formule payante), en
une seule operation: domaine commun, cookie `__Host-`/`HttpOnly; Secure; SameSite=Lax`, verification `Origin`, jeton CSRF, retrait du `localStorage`.

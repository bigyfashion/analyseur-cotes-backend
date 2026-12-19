# Supervision, journaux et alertes (serveur 26.5.0)

## Disponibilite
- `GET /api/v1/health`: version, etat, courriel, maintenance. Ne touche pas la base. Pour la supervision "le service repond".
- `GET /api/v1/ready`: sonde la base. 200 `{ok:true}` ou 503 `{ok:false}`, sans detail d'erreur. Pour la supervision "le service fonctionne".
- Recommande: un service de surveillance externe (UptimeRobot, Better Stack, Healthchecks, plan gratuit possible; aucune souscription
  sans autorisation) qui interroge `/ready` toutes les 5 minutes et ecrit a une adresse de secours. Sur l'offre gratuite de Render le service
  s'endort apres inactivite: la premiere requete peut prendre une minute; une sonde reguliere l'evite mais ne remplace pas une offre payante.

## Journaux
- Base: `security_log` (evenements) et table d'audit des actions d'administration. Retention 90 jours par defaut (`SECURITY_LOG_RETENTION_DAYS`, 30 a 365).
- Droits separes: le role applicatif peut ecrire et lire le journal, **jamais le modifier ni le supprimer**. La purge passe par la fonction
  `purger_journal_securite(jours)` (SECURITY DEFINER, plancher de 30 jours meme si on demande moins).
- Journal externe (copie hors de la base, protegee contre une compromission du serveur): `LOG_SINK_URL` (https), `LOG_SINK_TOKEN` (Bearer),
  `LOG_SINK_HMAC_KEY` (signature `X-Signature` de chaque lot). Lots de 50 ou toutes les 5 s. Panne du service: l'application ne ralentit pas,
  les evenements perdus sont comptes (`GET /admin/security-log` > `journalExterne`). Aucun mot de passe, jeton ni courriel complet n'est envoye (teste).

## Alertes (`ALERT_WEBHOOK_URL`, https obligatoire)
Evenements: reutilisation d'un jeton de renouvellement, utilisation de la route SETUP (reussie ou jeton invalide), rafale d'echecs de connexion, suspension de compte, changement de role, activation ou desactivation du 2e facteur, recuperation de compte reussie, echec d'envoi de courriel, privileges excessifs de la base, certificat de base non verifie, quota API a 80 % et 100 %, alerte d'essai. Une alerte du meme type n'est repetee qu'apres 5 minutes.
Verifier le circuit: `POST /admin/alerts/test` (1 par minute, evenement `alerte_test`).

## Chaque semaine (10 minutes)
Alerte d'essai recue; `/ready` vert; tableau `GET /admin/api-usage` (consommation et budget); journal sans pic d'echecs; sauvegarde recente.

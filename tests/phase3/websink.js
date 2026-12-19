// Puits HTTPS (alertes et journal externe) + faux fournisseur de cotes (HTTP), pour les essais locaux.
const https = require("https"), http = require("http"), fs = require("fs");
const cert = { key: fs.readFileSync("/tmp/smtpsink/key.pem"), cert: fs.readFileSync("/tmp/smtpsink/cert.pem") };
const crypto = require("crypto");
https.createServer(cert, (req, res) => {
  let body = "";
  req.on("data", (d) => (body += d));
  req.on("end", () => {
    if (req.url.startsWith("/panne")) { res.writeHead(500); return res.end("x"); }
    fs.appendFileSync("/tmp/audtests/sink_web.jsonl", JSON.stringify({ path: req.url, headers: req.headers, body, sigOk: req.headers["x-signature"] ? req.headers["x-signature"] === "sha256=" + crypto.createHmac("sha256", "cle-hmac-de-test").update(body).digest("hex") : null }) + "\n");
    res.writeHead(200); res.end("ok");
  });
}).listen(9443, "127.0.0.1", () => console.log("https sink 9443"));
let restant = 500;
http.createServer((req, res) => {
  fs.appendFileSync("/tmp/audtests/odds_up.jsonl", JSON.stringify({ url: req.url }) + "\n");
  restant -= 1;
  const u = new URL(req.url, "http://x");
  if (u.searchParams.get("apiKey") !== "CLE-SECRETE-PLATEFORME-12345") { res.writeHead(401); return res.end("{}"); }
  res.writeHead(200, { "Content-Type": "application/json", "x-requests-remaining": String(restant), "x-requests-used": String(500 - restant) });
  res.end(JSON.stringify(u.pathname.endsWith("/sports") || u.pathname.endsWith("/sports/") ? [{ key: "soccer_epl", title: "EPL" }] : [{ id: "evt1", home_team: "A", away_team: "B", bookmakers: [] }]));
}).listen(9911, "127.0.0.1", () => console.log("odds fake 9911"));

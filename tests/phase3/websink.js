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
const now0 = () => Date.now();
const evts = () => [
  { id: "evt-live", sport_key: "soccer_epl", commence_time: new Date(now0() - 30 * 60000).toISOString(), home_team: "Alpha FC", away_team: "Beta United" },
  { id: "evt-next", sport_key: "soccer_epl", commence_time: new Date(now0() + 26 * 3600000).toISOString(), home_team: "Gamma City", away_team: "Delta Town" },
];
const book = (k, d) => ({ key: k, title: k, last_update: new Date().toISOString(), markets: [{ key: "h2h", outcomes: [{ name: "Alpha FC", price: 1.4 }, { name: "Beta United", price: 7.5 + d }, { name: "Draw", price: 4.6 + d }] }] });
http.createServer((req, res) => {
  const u = new URL(req.url, "http://x");
  fs.appendFileSync("/tmp/audtests/odds_up.jsonl", JSON.stringify({ url: req.url }) + "\n");
  if (fs.existsSync("/tmp/audtests/odds_fail")) { res.writeHead(500); return res.end("{}"); }
  restant -= 1;
  if (u.searchParams.get("apiKey") !== "CLE-SECRETE-PLATEFORME-12345") { res.writeHead(401); return res.end("{}"); }
  const p = u.pathname;
  const estOdds = /\/odds\/?$/.test(p), estEvents = /\/events\/?$/.test(p), estScores = /\/scores\/?$/.test(p);
  const reponse = () => {
    const cout = estOdds ? (u.searchParams.get("markets") || "h2h").split(",").length : estScores ? 1 : 0;
    res.writeHead(200, { "Content-Type": "application/json", "x-requests-remaining": String(restant), "x-requests-used": String(500 - restant), "x-requests-last": String(cout) });
    if (estOdds) return res.end(JSON.stringify(evts().map((e) => Object.assign({}, e, { bookmakers: [book("pinnacle", 0), book("williamhill", 0.2), book("onexbet", -0.1)] }))));
    if (estEvents) return res.end(JSON.stringify(evts()));
    if (estScores) return res.end(JSON.stringify([]));
    res.end(JSON.stringify([{ key: "soccer_epl", title: "EPL", active: true, has_outrights: false }]));
  };
  if (estOdds) setTimeout(reponse, 350); else reponse();
}).listen(9911, "127.0.0.1", () => console.log("odds fake 9911"));

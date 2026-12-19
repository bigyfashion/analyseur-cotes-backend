const { SMTPServer } = require("smtp-server");
const fs = require("fs");
const { simpleParser } = require("mailparser");
const server = new SMTPServer({
  secure: false, authOptional: true, allowInsecureAuth: false,
  key: fs.readFileSync("key.pem"), cert: fs.readFileSync("cert.pem"),
  onAuth(auth, session, cb) { cb(null, { user: 1 }); },
  onData(stream, session, cb) {
    simpleParser(stream).then((m) => {
      fs.appendFileSync("/tmp/smtpsink/mails.jsonl", JSON.stringify({ to: m.to.text, subject: m.subject, text: m.text, tls: !!session.secure }) + "\n");
      cb();
    });
  },
});
server.listen(2525, "127.0.0.1", () => console.log("sink up"));

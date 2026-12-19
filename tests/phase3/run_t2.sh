#!/bin/bash
cd /home/claude/analyseur-cotes-backend
pkill -f "node server.js"; sleep 1
su postgres -c "psql -h /tmp -p 5544 -c 'DROP DATABASE IF EXISTS audit2' -c 'CREATE DATABASE audit2'" >/dev/null 2>&1
export DATABASE_URL="postgres://postgres@localhost:5544/audit2?host=/tmp" DATABASE_SSL=false
export JWT_SECRET="local-test-secret-which-is-long-enough-0123456789abcdef" SETUP_TOKEN="setup-token-local-de-test-assez-long-0123456789"
export CORS_ORIGIN="https://analyseur-cotes-de-paris.netlify.app" ORANGE_MONEY_WEBHOOK_SECRET="secret-orange-test" ORANGE_MONEY_CLIENT_ID=x ORANGE_MONEY_CLIENT_SECRET=x ORANGE_MONEY_MERCHANT_KEY=x PORT=3057 NODE_EXTRA_CA_CERTS=/tmp/smtpsink/cert.pem
export SMTP_HOST=localhost SMTP_PORT=2525 MAIL_FROM="Analyseur <noreply@test.local>" APP_URL="http://localhost:8099"
node db/init.js >/dev/null && node scripts/create-admin.js admin@test.local 'AdminPass-12345' >/dev/null
nohup node server.js > /tmp/audtests/srv_t2.log 2>&1 &
sleep 4
sed "s/26\.4\.0/26.6.0/g" /tmp/audtests/t2.py > /tmp/audtests/t2_p3.py
python3 /tmp/audtests/t2_p3.py
pkill -f "node server.js"

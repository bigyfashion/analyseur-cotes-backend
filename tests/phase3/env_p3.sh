export DATABASE_URL="postgres://postgres@localhost:5544/${P3DB:-p3}?host=/tmp"
export DATABASE_SSL=false
export JWT_SECRET="local-test-secret-which-is-long-enough-0123456789abcdef"
export SETUP_TOKEN="setup-token-local-test-0123456789abcdefghijklmnop"
export CORS_ORIGIN="http://localhost:8099"
export PORT=${PORT:-3080}
export NODE_EXTRA_CA_CERTS=/tmp/smtpsink/cert.pem
export SMTP_HOST=localhost SMTP_PORT=2525 MAIL_FROM="Analyseur <noreply@test.local>" APP_URL="http://localhost:8099"

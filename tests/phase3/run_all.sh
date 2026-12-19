#!/bin/bash
# Regression complete (phases 1, 2 et 3): chaque suite ecrit son journal /tmp/audtests/final_<nom>.log
cd /tmp/audtests
pkill -f "node server.js"; pkill -f serveweb.py; sleep 1
run() { n=$1; shift; echo "== $n"; timeout 1500 "$@" > final_$n.log 2>&1; echo "$n exit=$?"; }
bash run_t2.sh > final_t2_boot.log 2>&1; (cd /tmp/audtests; timeout 600 python3 t2_p3.py > final_t2.log 2>&1; echo "t2 exit=$?")
pkill -f "node server.js"; sleep 1
run t5 python3 t5.py
run t6 python3 t6.py
# base p4 pour t7 (role limite)
su postgres -c "psql -h /tmp -p 5544 -c 'DROP DATABASE IF EXISTS p4' -c 'CREATE DATABASE p4'" >/dev/null 2>&1
(cd /home/claude/analyseur-cotes-backend; . /tmp/audtests/env_p3.sh; export DATABASE_URL="postgres://postgres@localhost:5544/p4?host=/tmp"; node db/init.js >/dev/null; node scripts/create-admin.js admin@test.local 'AdminPass-12345' >/dev/null)
su postgres -c "psql -h /tmp -p 5544 -d p4 -q -v DBNAME=p4 -v app_password=\"'AppPw-test-123456'\" -v migrate_password=\"'MigPw-test-123456'\" -f /home/claude/analyseur-cotes-backend/db/roles.sql" >/dev/null 2>&1
run t7 python3 t7.py
run t8_k python3 t8_k.py
run t8_j python3 t8_j.py
run t8_j2 python3 t8_j2.py
run t8_m python3 t8_m.py
run t8_p python3 t8_p.py
run t8_n python3 t8_n.py
run t8_o python3 t8_o.py
run front14 python3 front14.py
run front15 python3 front15.py
run nonreg_front python3 nonreg_front.py
run nonreg_srv python3 nonreg_srv.py
python3 /home/claude/work/v15/outils/verifier-site.py /home/claude/work/v15/pwa > final_site.log 2>&1; echo "site exit=$?"
pkill -f "node server.js"; pkill -f serveweb.py
echo FINI > final_FINI

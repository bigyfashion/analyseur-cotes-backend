# Aide commune des tests de la phase 3 (serveur 26.5.0). Reprend les fonctions de la phase 2 (t5.py) et vise la base p3.
exec(open('/tmp/audtests/t5.py').read().split("# --- Preparation")[0])
ENVSH=". /tmp/audtests/env_p3.sh"
def psql(sql, db="p3"):
    return subprocess.run(["su","postgres","-c",f"psql -h /tmp -p 5544 -d {db} -tA -v ON_ERROR_STOP=1"],input=sql,capture_output=True,text=True)
def val(sql, db="p3"): return psql(sql, db).stdout.strip()
def newdb(name="p3", roles=False):
    subprocess.run(["su","postgres","-c",f"psql -h /tmp -p 5544 -c 'DROP DATABASE IF EXISTS {name}' -c 'CREATE DATABASE {name}'"],capture_output=True)
def clear_mail(): sh("rm -f /tmp/smtpsink/mails.jsonl")
def lien(mail, cle):
    m=re.search(r"#"+cle+r"=([A-Za-z0-9_-]+)", mail["text"]); return m.group(1) if m else None
def summary(titre):
    ok=sum(RES); print(f"\n== {titre}: {ok}/{len(RES)} =="); return ok==len(RES)

// Compare bcryptjs (JavaScript) et bcrypt natif (npm i bcrypt, dans un dossier a part) a cout identique,
// verifie que les hachages se lisent dans les deux sens, et mesure le debit. Ne modifie aucun compte.
//   node scripts/benchmark-bcrypt.js [nombre_de_hachages]      (le module natif est facultatif)
const bcryptjs = require("bcryptjs");
let natif = null;
try { natif = require("bcrypt"); } catch { /* absent */ }
const N = parseInt(process.argv[2] || "8", 10);
const COUT = 12;
async function mesurer(nom, lib) {
  const t0 = process.hrtime.bigint();
  let h;
  for (let i = 0; i < N; i++) h = await lib.hash("Mot-de-passe-de-test-" + i, COUT);
  const t1 = process.hrtime.bigint();
  for (let i = 0; i < N; i++) await lib.compare("Mot-de-passe-de-test-" + i, h.replace(/^/, ""));
  const t2 = process.hrtime.bigint();
  // Debit en parallele (ce qui compte quand plusieurs personnes se connectent en meme temps)
  const t3 = process.hrtime.bigint();
  await Promise.all(Array.from({ length: N }, (_, i) => lib.compare("Mot-de-passe-de-test-" + i, h)));
  const t4 = process.hrtime.bigint();
  const parallele = Number(t4 - t3) / 1e9;
  return {
    nom,
    hachage_ms: Math.round(Number(t1 - t0) / 1e6 / N),
    comparaison_ms: Math.round(Number(t2 - t1) / 1e6 / N),
    connexions_par_seconde_en_parallele: Math.round((N / parallele) * 10) / 10,
    exemple: h.slice(0, 7),
  };
}
(async () => {
  const sorties = [await mesurer("bcryptjs", bcryptjs)];
  if (natif) sorties.push(await mesurer("bcrypt natif", natif));
  console.log(JSON.stringify({ cout: COUT, essais: N, coeurs: require("os").cpus().length, resultats: sorties }, null, 2));
  if (natif) {
    const a = await bcryptjs.hash("croise-1", COUT), b = await natif.hash("croise-1", COUT);
    console.log("compatibilite bcryptjs -> natif:", await natif.compare("croise-1", a), "| natif -> bcryptjs:", await bcryptjs.compare("croise-1", b));
  } else {
    console.log("Module natif absent: installe-le dans un dossier de test (npm i bcrypt) pour comparer.");
  }
})();

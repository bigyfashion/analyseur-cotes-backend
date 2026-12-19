const { body, param, validationResult } = require("express-validator");

// Execute les regles puis renvoie 400 avec la liste des champs fautifs (jamais de 500
// pour une entree mal formee).
function validate(rules) {
  return [
    ...rules,
    (req, res, next) => {
      const errs = validationResult(req);
      if (errs.isEmpty()) return next();
      return res.status(400).json({
        error: "donnees invalides",
        champs: errs.array().map((e) => ({ champ: e.path, message: e.msg })),
      });
    },
  ];
}

const estTexte = (champ, { min = 1, max = 200 } = {}) =>
  body(champ)
    .exists({ values: "falsy" })
    .withMessage("requis")
    .bail()
    .isString()
    .withMessage("doit etre un texte")
    .bail()
    .isLength({ min, max })
    .withMessage(`entre ${min} et ${max} caracteres`);

const courriel = (champ = "email") =>
  body(champ)
    .exists({ values: "falsy" })
    .withMessage("requis")
    .bail()
    .isString()
    .withMessage("doit etre un texte")
    .bail()
    .trim()
    .toLowerCase()
    .isLength({ max: 254 })
    .withMessage("254 caracteres maximum")
    .bail()
    .isEmail()
    .withMessage("adresse courriel invalide");

// Pour la connexion et la reinitialisation: on n'impose pas le format (un ancien compte doit
// toujours pouvoir se connecter), seulement un texte de longueur raisonnable.
const courrielSouple = (champ = "email") =>
  body(champ)
    .exists({ values: "falsy" })
    .withMessage("requis")
    .bail()
    .isString()
    .withMessage("doit etre un texte")
    .bail()
    .trim()
    .toLowerCase()
    .isLength({ min: 3, max: 254 })
    .withMessage("entre 3 et 254 caracteres");

// bcrypt ne lit que les 72 premiers octets: au-dela, deux mots de passe differents seraient
// confondus. On impose donc 10 caracteres minimum et 72 octets maximum.
const motDePasse = (champ = "password") =>
  body(champ)
    .exists({ values: "falsy" })
    .withMessage("requis")
    .bail()
    .isString()
    .withMessage("doit etre un texte")
    .bail()
    .isLength({ min: 10 })
    .withMessage("10 caracteres minimum")
    .bail()
    .custom((v) => Buffer.byteLength(v, "utf8") <= 72)
    .withMessage("72 octets maximum");

module.exports = { validate, estTexte, courriel, courrielSouple, motDePasse, body, param };

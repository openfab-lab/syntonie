#!/usr/bin/env python3
"""Inscription des membres Syntonie — MVP : la fiche part par e-mail.

Un seul fichier, bibliothèque standard uniquement. Rien n'est stocké ici :
chaque fiche validée est envoyée à l'adresse de l'association (via Resend),
où elle est encodée à la main. Le numéro de membre est attribué à l'encodage.

  GET  /                   la fiche (www/index.html), porte OpenFab
  GET  /openfab/ /syntonie/  la même fiche, habillée selon la porte d'entrée
                           (l'adhésion va toujours à Syntonie ASBL)
  POST /api/verifier       valide la fiche et le code d'accueil, n'envoie rien
  POST /api/inscriptions   valide la fiche et l'envoie par e-mail, une fois le
                           paiement déclaré par la personne
  GET  /confirmer          page de la trésorerie, ouverte depuis le lien de l'e-mail
                           (la fiche signée voyage dans le fragment #, jamais
                           dans les journaux)
  POST /api/apercu         vérifie la signature, renvoie la fiche à relire
  POST /api/confirmer      paiement vu : envoie l'e-mail de bienvenue au membre
                           et renvoie les champs prêts à encoder dans Zoho Books
  GET  /health

Configuration par variables d'environnement :
  RESEND_API_KEY   clé Resend (envoi seul). Sans elle, l'envoi répond 503.
  MAIL_TO          destinataire (défaut contact@syntonie.be)
  MAIL_FROM        expéditeur (défaut Inscriptions Syntonie <inscription@syntonie.be>)
  ACCESS_CODE      code d'accueil, donné sur place par un·e bénévole. Vide =
                   pas de code demandé.
  TEST_MODE        "1" : bandeau TEST sur la page et [TEST] dans l'objet
  CONFIRM_SECRET   secret de signature du lien de confirmation. Vide = pas de
                   lien dans l'e-mail, pas d'e-mail de bienvenue.
  BASE_URL         adresse publique du service (défaut https://members.syntonie.be)
  DISCORD_INVITE_URL  invitation au Discord des membres (lien sans expiration)
  FEE              montant de la cotisation, en euros (défaut 25)
  PORT             défaut 8080
"""
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
RESEND_API_URL = os.environ.get("RESEND_API_URL", "https://api.resend.com/emails")
MAIL_TO = os.environ.get("MAIL_TO", "contact@syntonie.be")
MAIL_FROM = os.environ.get("MAIL_FROM", "Inscriptions Syntonie <inscription@syntonie.be>")
TEST_MODE = os.environ.get("TEST_MODE", "") == "1"
ACCESS_CODE = " ".join(os.environ.get("ACCESS_CODE", "").split()).lower()
CONFIRM_SECRET = os.environ.get("CONFIRM_SECRET", "").encode("utf-8")
BASE_URL = os.environ.get("BASE_URL", "https://members.syntonie.be").rstrip("/")
DISCORD_INVITE_URL = os.environ.get("DISCORD_INVITE_URL", "")
FEE = int(os.environ.get("FEE", "25"))
TOKEN_MAX_AGE = 90 * 24 * 3600  # un lien de confirmation vaut 90 jours
# Pas de terminal de carte à l'OpenFab : QR et virement manuel sont le même virement.
PAYMENTS = {"transfer": "virement (QR ou manuel), déclaré fait par la personne : à vérifier sur le compte"}
# Centres d'intérêt proposés en cases à cocher (section 02). Libellés en français
# pour l'équipe ; la page a ses propres libellés FR / NL / EN.
INTERESTS = {"print3d": "Impression 3D", "laser_cnc": "Découpe laser et CNC",
             "electronics": "Électronique et domotique", "code": "Hacking et programmation",
             "repair": "Réparation (self repair)", "other": "Autre"}
PORT = int(os.environ.get("PORT", "8080"))
WWW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "www")
MAX_BODY = 16 * 1024
RATE_MAX, RATE_WINDOW = 30, 600  # 30 fiches / 10 min par adresse IP

LIMITS = {"last_name": 100, "first_name": 100, "email": 200, "phone": 40, "guardian_name": 200,
          "pro_name": 200, "vat": 40, "smart": 200, "interests_other": 200, "place": 80, "terms_version": 20, "code": 40}
EMAIL_RE = re.compile(r"^[^\s@<>,;]+@[^\s@<>,;]+\.[^\s@<>,;]{2,}$")
# Portes d'entrée : même fiche, même compte, même équipe ; seuls l'habillage
# (thème de la Trame) et les textes changent. "/" reste OpenFab : les affiches
# déjà imprimées pointent vers members.syntonie.be/#c=<code>.
DOORS = {"openfab": {"name": "OpenFab", "theme": "openfab-light"},
         "syntonie": {"name": "Syntonie", "theme": "syntonie-light"}}
DEFAULT_DOOR = "openfab"
DOOR_PATHS = {"/": DEFAULT_DOOR, "/openfab": "openfab", "/openfab/": "openfab",
              "/syntonie": "syntonie", "/syntonie/": "syntonie"}
FONTS = {"atkinson-400.woff2", "atkinson-400i.woff2", "atkinson-700.woff2", "spectral-700.woff2"}
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/trame.css": ("trame.css", "text/css; charset=utf-8"),
          "/confirmer": ("confirmer.html", "text/html; charset=utf-8"),
          "/affiche": ("affiche.html", "text/html; charset=utf-8"),
          "/qrcode.js": ("qrcode.js", "text/javascript; charset=utf-8")}
CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; font-src 'self'; "
       "img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")

_lock = threading.Lock()
_hits = {}


def now():
    return dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")


def rate_ok(ip):
    t = time.time()
    with _lock:
        for key in [k for k, v in _hits.items() if not v or t - v[-1] > RATE_WINDOW]:
            del _hits[key]
        recent = [x for x in _hits.get(ip, []) if t - x < RATE_WINDOW]
        ok = len(recent) < RATE_MAX
        if ok:
            recent.append(t)
        _hits[ip] = recent
        return ok


def code_ok(given):
    if not ACCESS_CODE:
        return True
    return hmac.compare_digest(given.lower().encode("utf-8"), ACCESS_CODE.encode("utf-8"))


def clean(data, need_payment):
    """Valide et normalise la fiche. Renvoie (champs, erreur)."""
    if not isinstance(data, dict):
        return None, "format"
    out = {}
    for key, size in LIMITS.items():
        val = data.get(key, "")
        if not isinstance(val, str):
            return None, key
        out[key] = " ".join(val.split())[:size]
    out["email"] = out["email"].lower()
    picked = data.get("interests", [])
    if not isinstance(picked, list) or not all(isinstance(k, str) for k in picked):
        return None, "interests"
    out["interests"] = [k for k in INTERESTS if k in picked]
    if "other" not in out["interests"]:
        out["interests_other"] = ""
    else:  # « Autre » : plusieurs réponses séparées par des virgules, doublons retirés
        seen = {}
        for part in re.split(r"[,;]", out["interests_other"]):
            part = part.strip()
            if part and part.lower() not in seen:
                seen[part.lower()] = part
        out["interests_other"] = ", ".join(seen.values())
    out["lang"] = data.get("lang") if data.get("lang") in ("fr", "nl", "en") else "fr"
    out["door"] = data.get("door") if data.get("door") in DOORS else DEFAULT_DOOR
    out["is_minor"] = data.get("is_minor") is True
    out["guardian_accepted"] = data.get("guardian_accepted") is True
    for key in ("last_name", "first_name", "phone", "terms_version"):
        if not out[key]:
            return None, key
    if not EMAIL_RE.match(out["email"]):
        return None, "email"
    if data.get("accepted") is not True:
        return None, "accepted"
    if out["is_minor"] and not (out["guardian_name"] and out["guardian_accepted"]):
        return None, "guardian"
    if not out["is_minor"]:
        out["guardian_name"], out["guardian_accepted"] = "", False
    if not code_ok(out.pop("code")):
        return None, "code"
    out["payment"] = data.get("payment")
    if need_payment and out["payment"] not in PAYMENTS:
        return None, "payment"
    return out, None


def mail_text(f, stamp, year, link=""):
    yes = lambda b: "oui" if b else "non"
    lines = [
        "Nouvelle fiche d'inscription, membre adhérent.",
        "",
        "Nom : " + f["last_name"],
        "Prénom : " + f["first_name"],
        "E-mail : " + f["email"],
        "Téléphone : " + f["phone"],
        "Langue de la fiche : " + f["lang"],
        "Porte d'entrée : " + DOORS[f["door"]]["name"],
        "",
        "Mineur·e : " + yes(f["is_minor"]),
    ]
    if f["is_minor"]:
        lines += ["Personne responsable : " + f["guardian_name"],
                  "Lu et approuvé par la personne responsable : " + yes(f["guardian_accepted"])]
    lines += [
        "",
        "Professionnel, dénomination : " + (f["pro_name"] or "-"),
        "Numéro de TVA : " + (f["vat"] or "-"),
        "Smart, activité : " + (f["smart"] or "-"),
        "",
        "Centres d'intérêt : " + interests_text(f),
        "",
        "Lu et approuvé : oui",
        "Fiche version : " + f["terms_version"],
        "Fait à : " + (f["place"] or "-") + ", le " + stamp,
        "",
        "Cotisation %d : %s." % (year, PAYMENTS[f["payment"]]),
        "Communication du virement : Cotisation %d %s %s" % (year, f["last_name"], f["first_name"]),
        "",
        "Numéro de membre : à attribuer lors de l'encodage.",
        "Répondre à ce message écrit directement à la personne.",
    ]
    if link:
        lines += [
            "",
            "Quand le paiement est visible sur le compte, ouvrir ce lien (valable 90 jours) :",
            link,
            "La page montre la fiche ; un bouton envoie l'e-mail de bienvenue (avec",
            "l'invitation Discord) et donne les champs à encoder dans Zoho Books.",
        ]
    return "\n".join(lines)


def interests_text(f):
    names = [INTERESTS[k] for k in f["interests"] if k != "other"]
    if "other" in f["interests"]:
        names.append("autre" + (" : " + f["interests_other"] if f["interests_other"] else ""))
    return ", ".join(names) or "-"


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def sign(f, stamp, year, issued=None):
    """La fiche, signée : le serveur ne garde rien, le lien porte tout."""
    body = dict(f, stamp=stamp, year=year, iat=int(time.time() if issued is None else issued))
    raw = b64(json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    mac = b64(hmac.new(CONFIRM_SECRET, raw.encode("ascii"), hashlib.sha256).digest())
    return raw + "." + mac


def unsign(token):
    """Renvoie (fiche, erreur). Refuse une signature fausse ou un lien trop vieux."""
    if not CONFIRM_SECRET:
        return None, "off"
    if not isinstance(token, str) or token.count(".") != 1 or len(token) > 8000:
        return None, "token"
    raw, mac = token.split(".")
    good = b64(hmac.new(CONFIRM_SECRET, raw.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(mac, good):
        return None, "token"
    try:
        f = json.loads(unb64(raw))
    except ValueError:
        return None, "token"
    if not isinstance(f, dict) or time.time() - f.get("iat", 0) > TOKEN_MAX_AGE:
        return None, "expired"
    return f, None


def zoho_fields(f, number):
    """Les champs à recopier dans Zoho Books, dans l'ordre des écrans.
    Rien n'est envoyé à Zoho : la trésorerie encode, le script prépare."""
    name = f["first_name"] + " " + f["last_name"]
    contact = [
        ("Nom affiché (Display Name)", f["pro_name"] or name),
        ("Prénom", f["first_name"]),
        ("Nom", f["last_name"]),
        ("Société", f["pro_name"]),
        ("E-mail", f["email"]),
        ("Téléphone", f["phone"]),
        ("Numéro de TVA", f["vat"]),
        ("Remarques", "; ".join(x for x in [
            "Membre n° " + number if number else "",
            "Smart : " + f["smart"] if f["smart"] else "",
            "Mineur·e, responsable : " + f["guardian_name"] if f["is_minor"] else "",
            "Intérêts : " + interests_text(f),
        ] if x)),
    ]
    invoice = [
        ("Client", f["pro_name"] or name),
        ("Date", dt.date.today().isoformat()),
        ("Article", "Cotisation membre adhérent %d" % f["year"]),
        ("Quantité", "1"),
        ("Prix", "%d" % FEE),
        ("Paiement", "virement bancaire, %d,00 € reçus" % FEE),
        ("Référence du paiement", "Cotisation %d %s %s" % (f["year"], f["last_name"], f["first_name"])),
    ]
    return {"contact": contact, "invoice": invoice}


WELCOME = {
    "fr": ("Bienvenue à l'OpenFab",
           "Bonjour {first},\n\nVotre cotisation {year} est bien arrivée : vous êtes membre de "
           "Syntonie asbl et de l'OpenFab jusqu'au 31 décembre {year}.{number}\n\n"
           "{discord}Pour toute question, répondez simplement à cet e-mail.\n\nÀ bientôt à l'atelier,\n"
           "L'équipe de l'OpenFab",
           "\nVotre numéro de membre : {n}.",
           "Rejoignez les autres membres sur notre Discord :\n{url}\n\n"),
    "nl": ("Welkom bij OpenFab",
           "Hallo {first},\n\nJe lidgeld {year} is goed aangekomen: je bent lid van Syntonie vzw en "
           "OpenFab tot 31 december {year}.{number}\n\n"
           "{discord}Vragen? Antwoord gewoon op deze e-mail.\n\nTot snel in de werkplaats,\nHet OpenFab-team",
           "\nJe lidnummer: {n}.",
           "Kom bij de andere leden op onze Discord:\n{url}\n\n"),
    "en": ("Welcome to OpenFab",
           "Hello {first},\n\nYour {year} membership fee has arrived: you are a member of Syntonie asbl "
           "and OpenFab until 31 December {year}.{number}\n\n"
           "{discord}Any question? Just reply to this email.\n\nSee you at the workshop,\nThe OpenFab team",
           "\nYour member number: {n}.",
           "Join the other members on our Discord:\n{url}\n\n"),
}


# Porte Syntonie : même e-mail, sans l'atelier.
WELCOME_SYNTONIE = {
    "fr": ("Bienvenue à Syntonie",
           "Bonjour {first},\n\nVotre cotisation {year} est bien arrivée : vous êtes membre de "
           "Syntonie asbl jusqu'au 31 décembre {year}.{number}\n\n"
           "{discord}Pour toute question, répondez simplement à cet e-mail.\n\nÀ bientôt,\n"
           "L'équipe de Syntonie",
           WELCOME["fr"][2], WELCOME["fr"][3]),
    "nl": ("Welkom bij Syntonie",
           "Hallo {first},\n\nJe lidgeld {year} is goed aangekomen: je bent lid van Syntonie vzw "
           "tot 31 december {year}.{number}\n\n"
           "{discord}Vragen? Antwoord gewoon op deze e-mail.\n\nTot snel,\nHet Syntonie-team",
           WELCOME["nl"][2], WELCOME["nl"][3]),
    "en": ("Welcome to Syntonie",
           "Hello {first},\n\nYour {year} membership fee has arrived: you are a member of Syntonie asbl "
           "until 31 December {year}.{number}\n\n"
           "{discord}Any question? Just reply to this email.\n\nSee you soon,\nThe Syntonie team",
           WELCOME["en"][2], WELCOME["en"][3]),
}


def welcome_mail(f, number):
    table = WELCOME_SYNTONIE if f.get("door") == "syntonie" else WELCOME  # fiche sans porte = OpenFab
    subject, text, num_line, discord_line = table.get(f.get("lang"), table["fr"])
    text = text.format(
        first=f["first_name"], year=f["year"],
        number=num_line.format(n=number) if number else "",
        discord=discord_line.format(url=DISCORD_INVITE_URL) if DISCORD_INVITE_URL else "")
    return ("[TEST] " if TEST_MODE else "") + subject, text


def resend(to, reply_to, subject, text):
    body = json.dumps({"from": MAIL_FROM, "to": [to], "reply_to": reply_to,
                       "subject": subject, "text": text}).encode("utf-8")
    req = urllib.request.Request(RESEND_API_URL, data=body, method="POST", headers={
        "Authorization": "Bearer " + RESEND_API_KEY, "Content-Type": "application/json",
        "User-Agent": "syntonie-inscription/1.0"})
    with urllib.request.urlopen(req, timeout=15) as res:
        res.read()


def send_mail(f):
    stamp, year = now(), dt.date.today().year
    link = BASE_URL + "/confirmer#" + sign(f, stamp, year) if CONFIRM_SECRET else ""
    subject = "%sInscription membre : %s %s" % ("[TEST] " if TEST_MODE else "", f["last_name"], f["first_name"])
    resend(MAIL_TO, f["email"], subject, mail_text(f, stamp, year, link))
    return year


class Handler(BaseHTTPRequestHandler):
    server_version = "syntonie-inscription"

    def log_message(self, fmt, *args):  # pas de données personnelles dans les journaux
        pass

    def log(self, code, note=""):
        print("%s %s %d %s" % (self.command, urlparse(self.path).path, code, note), flush=True)

    def reply(self, code, body=b"", ctype="text/plain; charset=utf-8", note=""):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", CSP)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)
        self.log(code, note)

    def json(self, code, obj, note=""):
        self.reply(code, json.dumps(obj), "application/json", note)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/health":
            return self.reply(200, "ok")
        if path.startswith("/fonts/") and path[7:] in FONTS:
            with open(os.path.join(WWW, "fonts", path[7:]), "rb") as fh:
                return self.reply(200, fh.read(), "font/woff2")
        door = DOOR_PATHS.get(path)
        if door or path in STATIC:
            name, ctype = STATIC["/" if door else path]
            with open(os.path.join(WWW, name), "rb") as fh:
                body = fh.read()
            if door:
                body = body.replace(b"__DOOR__", door.encode()).replace(b"__THEME__", DOORS[door]["theme"].encode())
            if name.endswith(".html"):
                body = body.replace(b"__TEST_MODE__", b"1" if TEST_MODE else b"0")
                body = body.replace(b"__NEED_CODE__", b"1" if ACCESS_CODE else b"0")
            return self.reply(200, body, ctype)
        self.reply(404, "introuvable")

    do_HEAD = do_GET

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/inscriptions", "/api/verifier", "/api/apercu", "/api/confirmer"):
            return self.reply(404, "introuvable")
        sending = path == "/api/inscriptions"
        ip = self.headers.get("X-Forwarded-For", "").split(",")[-1].strip() or self.client_address[0]
        if not rate_ok(ip):
            return self.json(429, {"error": "rate"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if size <= 0 or size > MAX_BODY:
            return self.json(400, {"error": "body"})
        try:
            data = json.loads(self.rfile.read(size))
        except ValueError:
            return self.json(400, {"error": "json"})
        if path in ("/api/apercu", "/api/confirmer"):
            return self.confirm(data, path == "/api/confirmer")
        if isinstance(data, dict) and data.get("website"):  # champ piège rempli = robot
            return self.json(400, {"error": "format"})
        fields, err = clean(data, need_payment=sending)
        if err:
            return self.json(403 if err == "code" else 400, {"error": err})
        if not sending:
            return self.json(200, {"ok": True})
        if not RESEND_API_KEY:
            return self.json(503, {"error": "mail"}, "pas de clé d'envoi")
        try:
            year = send_mail(fields)
        except urllib.error.HTTPError as ex:
            return self.json(502, {"error": "mail"}, "envoi refusé : HTTP %d" % ex.code)
        except Exception as ex:
            return self.json(502, {"error": "mail"}, "envoi impossible : %s" % type(ex).__name__)
        self.json(201, {"year": year})

    def confirm(self, data, sending):
        """Trésorerie : relire la fiche signée, puis envoyer la bienvenue."""
        if not isinstance(data, dict):
            return self.json(400, {"error": "format"})
        f, err = unsign(data.get("token"))
        if err:
            return self.json(503 if err == "off" else 403, {"error": err})
        number = data.get("number", "")
        number = " ".join(number.split())[:20] if isinstance(number, str) else ""
        view = {"name": f["first_name"] + " " + f["last_name"], "email": f["email"], "lang": f["lang"],
                "year": f["year"], "stamp": f["stamp"], "discord": bool(DISCORD_INVITE_URL),
                "zoho": zoho_fields(f, number)}
        if not sending:
            return self.json(200, view)
        if not RESEND_API_KEY:
            return self.json(503, {"error": "mail"}, "pas de clé d'envoi")
        subject, text = welcome_mail(f, number)
        try:
            resend(f["email"], MAIL_TO, subject, text)
        except urllib.error.HTTPError as ex:
            return self.json(502, {"error": "mail"}, "bienvenue refusée : HTTP %d" % ex.code)
        except Exception as ex:
            return self.json(502, {"error": "mail"}, "bienvenue impossible : %s" % type(ex).__name__)
        self.json(201, view, "bienvenue envoyée")


def main():
    print("inscription : port %d, vers %s, test=%s, clé=%s, code d'accueil=%s, confirmation=%s, discord=%s" % (
        PORT, MAIL_TO, TEST_MODE, "oui" if RESEND_API_KEY else "NON (envoi coupé)",
        "oui" if ACCESS_CODE else "NON (fiche ouverte à tous)",
        "oui" if CONFIRM_SECRET else "NON (pas de lien ni de bienvenue)",
        "oui" if DISCORD_INVITE_URL else "NON (bienvenue sans lien Discord)"), flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()

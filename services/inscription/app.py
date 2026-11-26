#!/usr/bin/env python3
"""Inscription des membres Syntonie — MVP : la fiche part par e-mail.

Un seul fichier, bibliothèque standard uniquement. Rien n'est stocké ici :
chaque fiche validée est envoyée à l'adresse de l'association (via Resend),
où elle est encodée à la main. Le numéro de membre est attribué à l'encodage.

  GET  /                   la fiche (www/index.html)
  POST /api/verifier       valide la fiche et le code d'accueil, n'envoie rien
  POST /api/paiements      valide la fiche comme /api/verifier, puis crée une
                           commande Citizen Pay de la cotisation. Pour un
                           nouveau code, la page joint la commande précédente :
                           elle est annulée au mieux, et si elle est déjà
                           payée, c'est elle qui est renvoyée, sans en créer
                           une autre
  GET  /api/paiements/<n>  état de cette commande (attente, scanné, en cours,
                           payé, annulé), relayé depuis Citizen Pay
  POST /api/inscriptions   valide la fiche et l'envoie par e-mail, une fois le
                           paiement déclaré par la personne, ou vérifié ici
                           quand il passe par Citizen Pay
  GET  /health

Configuration par variables d'environnement :
  RESEND_API_KEY   clé Resend (envoi seul). Sans elle, l'envoi répond 503.
  MAIL_TO          destinataire (défaut contact@syntonie.be)
  MAIL_FROM        expéditeur (défaut Inscriptions Syntonie <inscription@syntonie.be>)
  ACCESS_CODE      code d'accueil, donné sur place par un·e bénévole. Vide =
                   pas de code demandé.
  TEST_MODE        "1" : bandeau TEST sur la page et [TEST] dans l'objet
  CITIZENPAY_PLACE lieu Citizen Pay qui reçoit la cotisation : son id (uuid).
  CITIZENPAY_API_KEY       clé d'API Citizen Pay de l'association (cpk_…),
                   portées orders:read et orders:write. Secrète : envoyée
                   seulement à CITIZENPAY_API_URL, jamais à la page ni aux
                   journaux. Sans elle ou sans lieu, pas de Citizen Pay :
                   virement et accueil seulement.
  CITIZENPAY_API_URL       défaut https://api2.citizenpay.xyz
  FEE_CENTS        cotisation en centimes (défaut 2500), doit valoir FEE de la page
  PORT             défaut 8080
"""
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
from urllib.parse import parse_qs, urlparse

RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
RESEND_API_URL = os.environ.get("RESEND_API_URL", "https://api.resend.com/emails")
MAIL_TO = os.environ.get("MAIL_TO", "contact@syntonie.be")
MAIL_FROM = os.environ.get("MAIL_FROM", "Inscriptions Syntonie <inscription@syntonie.be>")
TEST_MODE = os.environ.get("TEST_MODE", "") == "1"
ACCESS_CODE = " ".join(os.environ.get("ACCESS_CODE", "").split()).lower()
PAYMENTS = {"transfer": "virement bancaire, déclaré fait par la personne : à vérifier sur le compte",
            "desk": "par carte au terminal de l'accueil, déclaré par la personne : à vérifier sur le compte"}
CITIZENPAY_PLACE = os.environ.get("CITIZENPAY_PLACE", "").strip().lower()
CITIZENPAY_API_KEY = os.environ.get("CITIZENPAY_API_KEY", "").strip()
CITIZENPAY_API_URL = os.environ.get("CITIZENPAY_API_URL", "").strip().rstrip("/") or "https://api2.citizenpay.xyz"
# L'API des commandes ne connaît le lieu que par son id (uuid), pas par son nom.
PLACE_OK = bool(re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", CITIZENPAY_PLACE))
# Citizen Pay n'est proposé qu'avec un lieu et une clé.
CITIZENPAY = PLACE_OK and bool(CITIZENPAY_API_KEY)
FEE_CENTS = int(os.environ.get("FEE_CENTS", "") or "2500")
# États Citizen Pay → états montrés sur la page. Inconnu = attente.
STATUS = {"pending": "waiting", "scanned": "scanned", "confirming": "confirming", "paid": "paid",
          "cancelled": "cancelled", "failed": "cancelled", "refunded": "cancelled"}
# Secret du jeton de commande, tiré au démarrage et jamais écrit nulle part.
# Le jeton prouve que la commande a été créée ici : sans lui, le serveur
# refuse de relayer l'état d'une commande quelconque. Un redémarrage rend les
# jetons en cours invalides ; la personne passe alors par le virement.
PAY_SECRET = os.urandom(32)
UA = "syntonie-inscription/1.0"
PORT = int(os.environ.get("PORT", "8080"))
WWW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "www")
MAX_BODY = 16 * 1024
RATE_MAX, RATE_WINDOW = 30, 600  # 30 fiches / 10 min par adresse IP
# Suivi du paiement : la page demande l'état toutes les 2 s, soit 300 fois en
# 10 min. Les personnes à l'atelier partagent souvent la même adresse IP.
POLL_MAX = 1500
ORDER_PATH = re.compile(r"^/api/paiements/(\d{1,12})$")

LIMITS = {"last_name": 100, "first_name": 100, "email": 200, "phone": 40, "guardian_name": 200,
          "pro_name": 200, "vat": 40, "smart": 200, "interests": 1000, "place": 80, "terms_version": 20, "code": 40}
EMAIL_RE = re.compile(r"^[^\s@<>,;]+@[^\s@<>,;]+\.[^\s@<>,;]{2,}$")
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/qrcode.js": ("qrcode.js", "text/javascript; charset=utf-8")}
CSP = ("default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; "
       "img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")

_lock = threading.Lock()
_hits = {}
_polls = {}
_used = set()  # commandes déjà envoyées par e-mail (numéros seulement, en mémoire)
_reads = {}    # jeton de lecture de chaque commande créée ici : numéro → (jeton, heure), en mémoire


def now():
    return dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")


def rate_ok(ip, hits=_hits, limit=RATE_MAX):
    t = time.time()
    with _lock:
        for key in [k for k, v in hits.items() if not v or t - v[-1] > RATE_WINDOW]:
            del hits[key]
        recent = [x for x in hits.get(ip, []) if t - x < RATE_WINDOW]
        ok = len(recent) < limit
        if ok:
            recent.append(t)
        hits[ip] = recent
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
        out[key] = " ".join(val.split())[:size] if key != "interests" else val.strip()[:size]
    out["email"] = out["email"].lower()
    out["lang"] = data.get("lang") if data.get("lang") in ("fr", "nl", "en") else "fr"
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
    if need_payment and out["payment"] not in PAYMENTS and not (
            out["payment"] == "citizenpay" and CITIZENPAY):
        return None, "payment"
    return out, None


# ------------------------------------------------------------ Citizen Pay
# API des commandes de Citizen Pay, avec la clé de l'association (en-tête
# Authorization seulement). La commande reste lisible par qui connaît son
# numéro : elle ne porte aucun nom, seulement « Cotisation <année> OpenFab ».

def order_id(val):
    """Numéro de commande venu de la page ou de Citizen Pay, ou None."""
    if isinstance(val, bool):
        return None
    if isinstance(val, int) and 0 < val < 10 ** 12:
        return val
    if isinstance(val, str) and re.fullmatch(r"\d{1,12}", val):
        return int(val)
    return None


def pay_token(oid):
    return hmac.new(PAY_SECRET, b"order:%d" % oid, hashlib.sha256).hexdigest()


def token_ok(oid, token):
    return isinstance(token, str) and hmac.compare_digest(token.encode("utf-8"), pay_token(oid).encode("ascii"))


def cp_call(method, path, body=None, bearer=None, headers=None):
    """Appel à l'API Citizen Pay. Les erreurs ne citent jamais la clé."""
    head = {"Accept": "application/json", "User-Agent": UA,
            "Authorization": "Bearer " + (bearer or CITIZENPAY_API_KEY)}
    if body is not None:
        body = json.dumps(body).encode("utf-8")
        head["Content-Type"] = "application/json"
    head.update(headers or {})
    req = urllib.request.Request(CITIZENPAY_API_URL + path, data=body, method=method, headers=head)
    with urllib.request.urlopen(req, timeout=8) as res:
        data = json.loads(res.read(64 * 1024))
    if not isinstance(data, dict):
        raise ValueError("réponse inattendue")
    return data


def cp_order(oid):
    return cp_call("GET", "/v2/business/orders/%d" % oid)


def checkout_link(o):
    # Le lien de paiement est celui que Citizen Pay renvoie, pris tel quel : sa
    # forme lui appartient. On vérifie seulement que c'est une adresse web,
    # puisqu'il finit dans un QR et dans un lien de la page.
    link = o.get("checkout_url")
    if not isinstance(link, str) or len(link) > 500 or not re.fullmatch(r"https?://[^\s\"'<>\\]+", link):
        raise ValueError("pas de lien de paiement")
    return link


def create_order():
    """Crée la commande de la cotisation. Renvoie (numéro, lien de paiement)."""
    year = dt.date.today().year
    # Une clé d'idempotence neuve à chaque création : une demande répétée par
    # le réseau ne fait pas deux commandes, un nouveau code en fait bien une.
    made = cp_call("POST", "/v2/business/orders",
                   {"place_id": CITIZENPAY_PLACE, "amount": FEE_CENTS, "description": "Cotisation %d OpenFab" % year},
                   headers={"Idempotency-Key": os.urandom(16).hex()})
    oid = order_id(made.get("id"))
    if oid is None:
        raise ValueError("pas de numéro de commande")
    link = checkout_link(made)
    # Le jeton de lecture de la commande sert à suivre son état (voir
    # order_status). Il reste ici, en mémoire, et ne va pas à la page.
    read = made.get("client_token")
    if isinstance(read, str) and re.fullmatch(r"cot_[A-Za-z0-9_-]{20,100}", read):
        t = time.time()
        with _lock:
            for key in [k for k, v in _reads.items() if t - v[1] > 3600]:
                del _reads[key]
            _reads[oid] = (read, t)
    return oid, link


def order_status(oid):
    """État de la commande, pour le suivi toutes les 2 s.

    Lu avec le jeton de lecture de la commande (GET /v2/orders/<n>/status) :
    cette lecture a sa propre limite, par adresse IP, et laisse la limite de
    la clé (10 demandes par seconde, pour tout le service) aux créations et
    aux vérifications. Sans jeton connu, lecture avec la clé."""
    with _lock:
        read = _reads.get(oid)
    if read:
        return cp_call("GET", "/v2/orders/%d/status" % oid, bearer=read[0]).get("status")
    return cp_order(oid).get("status")


def order_paid(o):
    """La commande est payée, au bon montant, au lieu de l'association."""
    amount = o.get("amount")
    return (o.get("status") == "paid" and isinstance(amount, int) and not isinstance(amount, bool)
            and amount == FEE_CENTS and str(o.get("place_id") or "").lower() == CITIZENPAY_PLACE)


def drop_order(oid):
    """Annule au mieux la commande d'un code remplacé.

    Renvoie (commande, note) : la commande si elle est déjà payée, à garder,
    sinon None. Un refus ou une panne n'empêche jamais le nouveau code.

    Seule une commande que personne n'a ouverte est annulée. Dès qu'elle est
    scannée, un paiement peut être en route : l'annuler le laisserait sans
    commande, à rembourser à la main. Citizen Pay la laisse alors s'éteindre
    d'elle-même, quelques minutes plus tard."""
    try:
        o = cp_order(oid)
    except Exception as ex:
        return None, "commande %d illisible, laissée : %s" % (oid, type(ex).__name__)
    if order_paid(o):
        return o, "commande %d déjà payée, gardée" % oid
    if o.get("status") != "pending":
        return None, "commande %d laissée (%s)" % (oid, o.get("status"))
    try:
        cp_call("POST", "/v2/business/orders/%d/cancel" % oid)
        return None, "commande %d annulée" % oid
    except urllib.error.HTTPError as ex:
        return None, "annulation de %d refusée : HTTP %d" % (oid, ex.code)
    except Exception as ex:
        return None, "annulation de %d impossible : %s" % (oid, type(ex).__name__)


def mail_text(f, stamp, year):
    yes = lambda b: "oui" if b else "non"
    lines = [
        "Nouvelle fiche d'inscription, membre adhérent.",
        "",
        "Nom : " + f["last_name"],
        "Prénom : " + f["first_name"],
        "E-mail : " + f["email"],
        "Téléphone : " + f["phone"],
        "Langue de la fiche : " + f["lang"],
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
        "Centres d'intérêt :",
        f["interests"] or "-",
        "",
        "Lu et approuvé : oui",
        "Fiche version : " + f["terms_version"],
        "Fait à : " + (f["place"] or "-") + ", le " + stamp,
        "",
    ]
    if f["payment"] == "citizenpay":
        lines += ["Cotisation %d : payée via Citizen Pay, commande n° %d (%s €), "
                  "paiement vérifié par le serveur auprès de Citizen Pay." % (
                      year, f["order"], "%d,%02d" % divmod(FEE_CENTS, 100))]
    else:
        lines += ["Cotisation %d : %s." % (year, PAYMENTS[f["payment"]]),
                  "Communication du virement : Cotisation %d %s %s" % (year, f["last_name"], f["first_name"])]
    lines += [
        "",
        "Numéro de membre : à attribuer lors de l'encodage.",
        "Répondre à ce message écrit directement à la personne.",
    ]
    return "\n".join(lines)


def send_mail(f):
    stamp, year = now(), dt.date.today().year
    subject = "%sInscription membre : %s %s" % ("[TEST] " if TEST_MODE else "", f["last_name"], f["first_name"])
    body = json.dumps({"from": MAIL_FROM, "to": [MAIL_TO], "reply_to": f["email"],
                       "subject": subject, "text": mail_text(f, stamp, year)}).encode("utf-8")
    req = urllib.request.Request(RESEND_API_URL, data=body, method="POST", headers={
        "Authorization": "Bearer " + RESEND_API_KEY, "Content-Type": "application/json",
        "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as res:
        res.read()
    return year


class Handler(BaseHTTPRequestHandler):
    server_version = "syntonie-inscription"

    def log_message(self, fmt, *args):  # pas de données personnelles dans les journaux
        pass

    def log(self, code, note=""):
        print("%s %s %d %s" % (self.command, urlparse(self.path).path, code, note), flush=True)

    def reply(self, code, body=b"", ctype="text/plain; charset=utf-8", note="", quiet=False):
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
        if not quiet:
            self.log(code, note)

    def json(self, code, obj, note="", quiet=False):
        self.reply(code, json.dumps(obj), "application/json", note, quiet)

    def ip(self):
        return self.headers.get("X-Forwarded-For", "").split(",")[-1].strip() or self.client_address[0]

    def do_GET(self):
        url = urlparse(self.path)
        path = url.path
        if path == "/health":
            return self.reply(200, "ok")
        match = ORDER_PATH.match(path)
        if match and CITIZENPAY and self.command == "GET":
            return self.pay_status(int(match.group(1)), parse_qs(url.query).get("token", [""])[0])
        if path in STATIC:
            name, ctype = STATIC[path]
            with open(os.path.join(WWW, name), "rb") as fh:
                body = fh.read()
            if name == "index.html":
                body = body.replace(b"__TEST_MODE__", b"1" if TEST_MODE else b"0")
                body = body.replace(b"__NEED_CODE__", b"1" if ACCESS_CODE else b"0")
                body = body.replace(b"__CITIZENPAY__", b"1" if CITIZENPAY else b"0")
            return self.reply(200, body, ctype)
        self.reply(404, "introuvable")

    do_HEAD = do_GET

    def pay_status(self, oid, token):
        if not rate_ok(self.ip(), _polls, POLL_MAX):
            return self.json(429, {"error": "rate"})
        if not token_ok(oid, token):
            return self.json(403, {"error": "token"})
        try:
            status = order_status(oid)
        except urllib.error.HTTPError as ex:
            return self.json(502, {"error": "pay"}, "Citizen Pay : HTTP %d" % ex.code)
        except Exception as ex:
            return self.json(502, {"error": "pay"}, "Citizen Pay injoignable : %s" % type(ex).__name__)
        # Une ligne toutes les 2 s par personne qui paie : on ne journalise
        # que la fin (payé ou annulé) et les erreurs.
        shown = STATUS.get(status, "waiting")
        self.json(200, {"status": shown}, "commande %d : %s" % (oid, shown),
                  quiet=shown not in ("paid", "cancelled"))

    def do_POST(self):
        path = urlparse(self.path).path
        if path not in ("/api/inscriptions", "/api/verifier", "/api/paiements"):
            return self.reply(404, "introuvable")
        if path == "/api/paiements" and not CITIZENPAY:
            return self.reply(404, "introuvable")
        sending = path == "/api/inscriptions"
        if not rate_ok(self.ip()):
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
        if isinstance(data, dict) and data.get("website"):  # champ piège rempli = robot
            return self.json(400, {"error": "format"})
        fields, err = clean(data, need_payment=sending)
        if err:
            return self.json(403 if err == "code" else 400, {"error": err})
        if path == "/api/paiements":
            # Nouveau code : la page joint la commande qu'il remplace, avec son
            # jeton. Elle est annulée au mieux, pour qu'un vieux QR ne puisse
            # plus être payé. Si elle est déjà payée, c'est elle qu'on renvoie.
            note = ""
            prev = order_id(data.get("previous"))
            if prev is not None and token_ok(prev, data.get("previous_token")):
                kept, note = drop_order(prev)
                if kept is not None:
                    try:
                        link = checkout_link(kept)
                    except ValueError:
                        link = ""
                    return self.json(200, {"order": prev, "token": pay_token(prev), "url": link, "status": "paid"}, note)
                note = ", " + note
            try:
                oid, link = create_order()
            except urllib.error.HTTPError as ex:
                return self.json(502, {"error": "pay"}, "création refusée par Citizen Pay : HTTP %d%s" % (ex.code, note))
            except Exception as ex:
                return self.json(502, {"error": "pay"}, "création impossible : %s%s" % (type(ex).__name__, note))
            return self.json(201, {"order": oid, "token": pay_token(oid), "url": link}, "commande %d%s" % (oid, note))
        if not sending:
            return self.json(200, {"ok": True})
        if not RESEND_API_KEY:
            return self.json(503, {"error": "mail"}, "pas de clé d'envoi")
        oid = None
        if fields["payment"] == "citizenpay":
            oid = order_id(data.get("order"))
            if oid is None or not token_ok(oid, data.get("token")):
                return self.json(402, {"error": "unpaid"}, "jeton absent ou faux")
            try:
                paid = order_paid(cp_order(oid))
            except Exception as ex:
                return self.json(502, {"error": "pay"}, "vérification impossible : %s" % type(ex).__name__)
            if not paid:
                return self.json(402, {"error": "unpaid"}, "commande %d non payée ici" % oid)
            # Une commande payée ne vaut que pour une fiche : la seconde
            # demande (double clic, deux onglets, rejeu) n'envoie rien.
            with _lock:
                if oid in _used:
                    return self.json(409, {"error": "used"}, "commande %d déjà envoyée" % oid)
                _used.add(oid)
            fields["order"] = oid
        try:
            year = send_mail(fields)
        except urllib.error.HTTPError as ex:
            self.release(oid)
            return self.json(502, {"error": "mail"}, "envoi refusé : HTTP %d" % ex.code)
        except Exception as ex:
            self.release(oid)
            return self.json(502, {"error": "mail"}, "envoi impossible : %s" % type(ex).__name__)
        self.json(201, {"year": year})

    @staticmethod
    def release(oid):
        if oid is not None:
            with _lock:
                _used.discard(oid)


def main():
    # La clé Citizen Pay n'est jamais écrite : on dit seulement si elle est là.
    if CITIZENPAY:
        cp = "%s via %s, clé présente" % (CITIZENPAY_PLACE, CITIZENPAY_API_URL)
    elif CITIZENPAY_PLACE and not PLACE_OK:
        cp = "NON (CITIZENPAY_PLACE doit être l'id du lieu, un uuid)"
    elif CITIZENPAY_PLACE:
        cp = "NON (pas de clé CITIZENPAY_API_KEY)"
    elif CITIZENPAY_API_KEY:
        cp = "NON (clé présente, mais pas de lieu CITIZENPAY_PLACE)"
    else:
        cp = "non"
    print("inscription : port %d, vers %s, test=%s, clé=%s, code d'accueil=%s, citizen pay=%s" % (
        PORT, MAIL_TO, TEST_MODE, "oui" if RESEND_API_KEY else "NON (envoi coupé)",
        "oui" if ACCESS_CODE else "NON (fiche ouverte à tous)", cp), flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()

"""Tests du service d'inscription : python3 -m unittest test_app (stdlib seule)."""
import json
import os
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SENT = []


class FakeResend(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        SENT.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")


fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeResend)
threading.Thread(target=fake.serve_forever, daemon=True).start()
os.environ.update(RESEND_API_KEY="k", RESEND_API_URL="http://127.0.0.1:%d/" % fake.server_port,
                  CONFIRM_SECRET="s3cret", DISCORD_INVITE_URL="https://discord.gg/exemple",
                  ACCESS_CODE="fablab", TEST_MODE="1")
import app  # noqa: E402

srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d" % srv.server_port

FICHE = {"lang": "nl", "last_name": "Moreau", "first_name": "Inès", "email": "Ines@Example.org",
         "phone": "0470 00 00 00", "is_minor": False, "guardian_name": "", "pro_name": "", "vat": "",
         "smart": "", "interests": ["repair", "print3d", "other", "bogus"], "interests_other": "tricot",
         "code": "FabLab", "accepted": True, "guardian_accepted": False, "terms_version": "2026-01",
         "place": "Ixelles", "website": ""}


def post(path, data):
    req = urllib.request.Request(BASE + path, data=json.dumps(data).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as res:
            return res.status, json.loads(res.read())
    except urllib.error.HTTPError as ex:
        return ex.code, json.loads(ex.read())


class Clean(unittest.TestCase):
    def test_interests_allow_list_in_order(self):
        f, err = app.clean(dict(FICHE, payment="transfer"), True)
        self.assertIsNone(err)
        self.assertEqual(f["interests"], ["print3d", "repair", "other"])
        self.assertEqual(app.interests_text(f), "Impression 3D, Réparation (self repair), autre : tricot")

    def test_other_text_dropped_without_other(self):
        f, _ = app.clean(dict(FICHE, interests=["code"], payment="transfer"), True)
        self.assertEqual(f["interests_other"], "")

    def test_interests_must_be_a_list(self):
        self.assertEqual(app.clean(dict(FICHE, interests="laser"), False)[1], "interests")

    def test_card_payment_is_gone(self):
        self.assertEqual(app.clean(dict(FICHE, payment="desk"), True)[1], "payment")


class Token(unittest.TestCase):
    def setUp(self):
        self.f, _ = app.clean(dict(FICHE, payment="transfer"), True)

    def test_round_trip(self):
        back, err = app.unsign(app.sign(self.f, "2026-11-27T10:00:00+01:00", 2026))
        self.assertIsNone(err)
        self.assertEqual(back["first_name"], "Inès")

    def test_tampered(self):
        raw, mac = app.sign(self.f, "x", 2026).split(".")
        other = app.sign(dict(self.f, email="evil@example.org"), "x", 2026).split(".")[0]
        self.assertEqual(app.unsign(other + "." + mac)[1], "token")
        self.assertEqual(app.unsign(raw + ".AAAA")[1], "token")
        self.assertEqual(app.unsign("nope")[1], "token")

    def test_expired(self):
        old = app.sign(self.f, "x", 2026, issued=time.time() - app.TOKEN_MAX_AGE - 10)
        self.assertEqual(app.unsign(old)[1], "expired")


class Flow(unittest.TestCase):
    def test_sign_up_then_confirm(self):
        SENT.clear()
        self.assertEqual(post("/api/inscriptions", dict(FICHE, payment="desk"))[0], 400)
        code, _ = post("/api/inscriptions", dict(FICHE, payment="transfer"))
        self.assertEqual(code, 201)
        team = SENT.pop()
        self.assertEqual(team["to"], ["contact@syntonie.be"])
        self.assertIn("Centres d'intérêt : Impression 3D, Réparation (self repair), autre : tricot", team["text"])
        link = [l for l in team["text"].splitlines() if "/confirmer#" in l][0]
        self.assertTrue(link.startswith("https://members.syntonie.be/confirmer#"))
        token = link.split("#", 1)[1]

        code, view = post("/api/apercu", {"token": token, "number": "  0142 "})
        self.assertEqual(code, 200)
        self.assertEqual(SENT, [], "l'aperçu n'envoie rien")
        remarks = dict(view["zoho"]["contact"])["Remarques"]
        self.assertIn("Membre n° 0142", remarks)

        code, view = post("/api/confirmer", {"token": token, "number": "0142"})
        self.assertEqual(code, 201)
        mail = SENT.pop()
        self.assertEqual(mail["to"], ["ines@example.org"])
        self.assertEqual(mail["reply_to"], "contact@syntonie.be")
        self.assertTrue(mail["subject"].startswith("[TEST] Welkom"))
        self.assertIn("https://discord.gg/exemple", mail["text"])
        self.assertIn("0142", mail["text"])

        self.assertEqual(post("/api/confirmer", {"token": token[:-3] + "abc"})[0], 403)

    def test_confirm_page_served(self):
        with urllib.request.urlopen(BASE + "/confirmer") as res:
            body = res.read().decode()
        self.assertIn("Paiement vu", body)
        self.assertNotIn("__TEST_MODE__", body)

    def test_other_interests_split_on_commas(self):
        f, err = app.clean(dict(FICHE, interests=["other"], interests_other="textile ; vitrail,, Textile , "), False)
        self.assertIsNone(err)
        self.assertEqual(f["interests_other"], "textile, vitrail")

    def test_doors(self):
        for path, theme in (("/", "openfab-light"), ("/openfab/", "openfab-light"), ("/syntonie/", "syntonie-light")):
            with urllib.request.urlopen(BASE + path) as res:
                body = res.read().decode()
            self.assertIn('data-theme="%s"' % theme, body)
            self.assertNotIn("__DOOR__", body)
        with urllib.request.urlopen(BASE + "/fonts/spectral-700.woff2") as res:
            self.assertEqual(res.headers["Content-Type"], "font/woff2")
        with urllib.request.urlopen(BASE + "/trame.css") as res:
            self.assertIn("--motif", res.read().decode())

    def test_syntonie_door_mail_and_welcome(self):
        SENT.clear()
        code, _ = post("/api/inscriptions", dict(FICHE, lang="fr", door="syntonie", payment="transfer"))
        self.assertEqual(code, 201)
        team = SENT.pop()
        self.assertIn("Porte d'entrée : Syntonie", team["text"])
        self.assertIn("Communication du virement : Cotisation", team["text"])
        token = [l for l in team["text"].splitlines() if "/confirmer#" in l][0].split("#", 1)[1]
        self.assertEqual(post("/api/confirmer", {"token": token})[0], 201)
        self.assertEqual(SENT.pop()["subject"], "[TEST] Bienvenue à Syntonie")

    def test_unknown_door_is_openfab(self):
        f, _ = app.clean(dict(FICHE, door="../etc", payment="transfer"), True)
        self.assertEqual(f["door"], "openfab")
        self.assertTrue(app.welcome_mail(dict(f, year=2026), "")[0].endswith("Welkom bij OpenFab"))

    def test_poster_page_served(self):
        with urllib.request.urlopen(BASE + "/affiche") as res:
            body = res.read().decode()
        self.assertIn("FARDE D'ACCUEIL", body)
        self.assertIn('"/#c="', body)


if __name__ == "__main__":
    unittest.main()

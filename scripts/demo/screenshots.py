"""Captures d'écran pour le rapport (application + Grafana + Prometheus), via Playwright.

Exécuté dans l'image officielle Playwright (voir scripts/demo/screenshots.sh).
Variables : APP_URL, APP_PASSWORD (mot de passe des comptes de démo), ADMIN_PASSWORD,
GRAFANA_PASSWORD, OUT (dossier de sortie).
"""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

APP = os.environ.get("APP_URL", "https://pcb.localhost")
OUT = Path(os.environ.get("OUT", "/out"))
OUT.mkdir(parents=True, exist_ok=True)
DEMO_PWD = os.environ["APP_PASSWORD"]


def app_login(page, email, password):
    page.goto(APP)
    page.fill("input[type=email]", email)
    page.fill("input[type=password]", password)
    page.click("button[type=submit]")
    page.wait_for_selector("header")


def shot(page, name, wait=1500):
    page.wait_for_timeout(wait)
    page.screenshot(path=str(OUT / f"{name}.png"))
    print(f"capture : {name}.png")


with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={"width": 1400, "height": 860}, ignore_https_errors=True, locale="fr-FR")
    page = ctx.new_page()

    # --- Application ---------------------------------------------------------
    page.goto(APP)
    shot(page, "app-connexion", 800)
    app_login(page, "operator@pcb-inspect.fr", DEMO_PWD)
    shot(page, "app-lots")
    page.click("tbody tr.clickable >> nth=0")
    page.wait_for_selector(".grid")
    shot(page, "app-lot-detail", 3000)
    page.click("text=Déconnexion")

    app_login(page, "expert@pcb-inspect.fr", DEMO_PWD)
    page.wait_for_selector("section h2")
    shot(page, "app-validation-expert", 2500)
    page.click("text=Déconnexion")

    app_login(page, "admin@pcb-inspect.fr", os.environ["ADMIN_PASSWORD"])
    page.click("text=Comptes")
    shot(page, "app-comptes-admin")

    # --- Grafana ---------------------------------------------------------------
    g = "https://grafana.pcb.localhost"
    page.goto(f"{g}/login")
    page.fill("input[name=user]", "admin")
    page.fill("input[name=password]", os.environ["GRAFANA_PASSWORD"])
    page.click("button[type=submit]")
    page.wait_for_url(lambda u: "/login" not in u)
    page.wait_for_load_state("networkidle")
    rng = os.environ.get("GRAFANA_RANGE", "from=now-45m&to=now")
    for uid, name in [
        ("pcb-api-slo", "grafana-api-slo"),
        ("pcb-worker", "grafana-worker"),
        ("pcb-securite", "grafana-securite"),
        ("pcb-finops", "grafana-finops"),
    ]:
        page.goto(f"{g}/d/{uid}?var-namespace=pcb-prod&{rng}&kiosk&theme=light")
        shot(page, name, 6000)

    # --- Prometheus : état des alertes ----------------------------------------
    page.goto("https://prometheus.pcb.localhost/alerts?search=PCB")
    shot(page, "prometheus-alertes", 3000)
    browser.close()

"""Abre o app num navegador sem tela para ele não dormir por falta de uso.

Se o app já estiver dormindo, clica no botão para acordá-lo e espera ele subir.
Roda pelo GitHub Actions (.github/workflows/manter-acordado.yml).
"""
import os
import sys

from playwright.sync_api import sync_playwright

URL = os.environ.get("APP_URL", "https://categorias-decminas.streamlit.app/")

with sync_playwright() as p:
    navegador = p.chromium.launch()
    pagina = navegador.new_page()
    pagina.goto(URL, wait_until="domcontentloaded", timeout=120_000)
    pagina.wait_for_timeout(15_000)
    botao = pagina.get_by_role("button", name="get this app back up")
    if botao.count():
        print("App estava dormindo: acordando.")
        botao.first.click()
        pagina.wait_for_timeout(90_000)
    else:
        print("App acordado.")
    # mantém a sessão aberta: conta como uso e dá tempo de o app carregar a base na tela de senha,
    # para quem entrar depois já encontrar tudo pronto
    pagina.wait_for_timeout(75_000)
    navegador.close()
sys.exit(0)

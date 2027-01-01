"""Adaptateur d'exemple pour un nouveau projet : application déjà démarrée sur une URL de base fixe.

À copier et adapter (nom de classe, démarrage éventuel de l'application, chemin du driver Chrome).
"""
from __future__ import annotations


class AdaptateurExemple:
    def __init__(self, url_base: str = "http://127.0.0.1:5000"):
        self.url_base = url_base.rstrip("/")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        pass

    def url(self, page: str) -> str:
        return f"{self.url_base}/{page.lstrip('/')}"

    def driver(self):
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options

        options = Options()
        options.add_argument("--headless=new")
        return webdriver.Chrome(options=options)

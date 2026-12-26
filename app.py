"""Avvio e pagine web del prototipo.

Due sole pagine: la home, con il pulsante per importare i dati demo,
e la schermata di consultazione della pratica. I dati restano nel
file SQLite `gestionale.db`, quindi sopravvivono a refresh e riavvio.
"""

import os

from flask import Flask, redirect, render_template, url_for

import database
from gestionale import formatta_euro

BASE = os.path.dirname(os.path.abspath(__file__))
PERCORSO_DB = os.path.join(BASE, "gestionale.db")
JSON_DEMO = os.path.join(BASE, "data", "prenotazione_demo.json")
CSV_DEMO = os.path.join(BASE, "data", "movimenti_bancari_demo.csv")

app = Flask(__name__)
app.jinja_env.filters["euro"] = formatta_euro


@app.route("/")
def home():
    connessione = database.apri_database(PERCORSO_DB)
    pratiche = connessione.execute(
        "SELECT codice, iban_virtuale, destinazione FROM pratiche ORDER BY codice"
    ).fetchall()
    connessione.close()
    return render_template("home.html", pratiche=pratiche)


@app.route("/importa-demo", methods=["POST"])
def importa_demo():
    connessione = database.apri_database(PERCORSO_DB)
    codice = database.importa_prenotazione(connessione, JSON_DEMO)
    database.importa_movimenti(connessione, CSV_DEMO)
    connessione.close()
    return redirect(url_for("pratica", codice=codice))


@app.route("/pratica/<codice>")
def pratica(codice):
    connessione = database.apri_database(PERCORSO_DB)
    dati = database.leggi_pratica(connessione, codice)
    connessione.close()
    if dati is None:
        return "Pratica non trovata", 404
    return render_template("pratica.html", pratica=dati)


if __name__ == "__main__":
    app.run(debug=True)

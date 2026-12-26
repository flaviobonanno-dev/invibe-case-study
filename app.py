"""Avvio e pagine web del gestionale interattivo.

L'operatore naviga tra dashboard, catalogo servizi e pratiche;
crea pratiche scegliendo piano rate e partecipanti, compone le
quote scegliendo i servizi dal catalogo, registra o importa i
bonifici e vede rate, residui e totali ricalcolarsi a ogni scelta.
I dati restano nel file SQLite `gestionale.db`, quindi sopravvivono
a refresh e riavvio.
"""

import os
import sqlite3
import tempfile

from flask import (Flask, abort, flash, redirect, render_template,
                   request, session, url_for)

import database
from gestionale import euro_in_centesimi, formatta_euro

BASE = os.path.dirname(os.path.abspath(__file__))
PERCORSO_DB = os.environ.get(
    "GESTIONALE_DB", os.path.join(BASE, "gestionale.db"))
JSON_DEMO = os.path.join(BASE, "data", "prenotazione_demo.json")
CSV_DEMO = os.path.join(BASE, "data", "movimenti_bancari_demo.csv")

app = Flask(__name__)
app.secret_key = "prototipo-invibe"  # solo per i messaggi flash
app.jinja_env.filters["euro"] = formatta_euro


def apri():
    return database.apri_database(PERCORSO_DB)


# Ruoli senza portale di accesso, come chiede la consegna (niente
# login): un selettore in alto a destra sceglie tra utente base
# (sola consultazione) e utente staff (gestione completa). La
# distinzione è applicata anche lato server, non solo nascosta
# nella pagina: le azioni di gestione rifiutano l'utente base.
RUOLI = ("base", "staff")


@app.context_processor
def inietta_ruolo():
    return {"ruolo": session.get("ruolo", "staff")}


@app.route("/ruolo", methods=["POST"])
def cambia_ruolo():
    ruolo = request.form.get("ruolo", "staff")
    session["ruolo"] = ruolo if ruolo in RUOLI else "staff"
    return redirect(request.referrer or url_for("home"))


@app.before_request
def solo_staff_puo_modificare():
    if request.method == "POST" and request.endpoint != "cambia_ruolo":
        if session.get("ruolo", "staff") != "staff":
            flash("Vista utente base: sola consultazione, "
                  "le modifiche sono riservate allo staff.", "errore")
            return redirect(request.referrer or url_for("home"))


def servizi_scelti_dal_form(connessione):
    """Servizi spuntati nella UI, con l'importo eventualmente corretto."""
    scelti = []
    for servizio in database.leggi_catalogo(connessione):
        if request.form.get(f"servizio_{servizio['id']}"):
            importo_testo = request.form.get(
                f"importo_{servizio['id']}", "").strip()
            importo = (euro_in_centesimi(importo_testo) if importo_testo
                       else servizio["prezzo_centesimi"])
            scelti.append((servizio["id"], servizio["nome"], importo))
    nome_extra = request.form.get("servizio_extra_nome", "").strip()
    importo_extra = request.form.get("servizio_extra_importo", "").strip()
    if nome_extra and importo_extra:
        scelti.append((None, nome_extra, euro_in_centesimi(importo_extra)))
    return scelti


# ---------------------------------------------------------------- dashboard

@app.route("/")
def home():
    connessione = apri()
    pratiche = database.elenco_pratiche(
        connessione,
        ricerca=request.args.get("ricerca", "").strip(),
        stato=request.args.get("stato", ""))
    catalogo = database.leggi_catalogo(connessione)
    connessione.close()
    totali = {
        "dovuto": sum(p["totale_dovuto"] for p in pratiche),
        "pagato": sum(p["totale_pagato"] for p in pratiche),
        "residuo": sum(p["totale_residuo"] for p in pratiche),
    }
    return render_template("home.html", pratiche=pratiche, totali=totali,
                           catalogo=catalogo,
                           ricerca=request.args.get("ricerca", ""),
                           stato=request.args.get("stato", ""))


@app.route("/pratiche/nuova", methods=["POST"])
def nuova_pratica():
    piano = []
    for numero in (1, 2, 3):
        percentuale = request.form.get(f"percentuale_{numero}", "").strip()
        scadenza = request.form.get(f"scadenza_{numero}", "").strip()
        if percentuale and scadenza:
            piano.append((int(percentuale), scadenza))
    connessione = apri()
    try:
        codice = database.crea_pratica(
            connessione,
            request.form["codice"].strip(),
            request.form["iban_virtuale"].strip(),
            request.form.get("destinazione", "").strip(),
            piano)
    except (ValueError, sqlite3.IntegrityError) as errore:
        flash(f"Pratica non creata: {errore}", "errore")
        connessione.close()
        return redirect(url_for("home"))
    nome = request.form.get("partecipante_nome", "").strip()
    if nome:
        database.aggiungi_partecipante(
            connessione, codice, nome, servizi_scelti_dal_form(connessione))
    connessione.close()
    flash(f"Pratica {codice} creata.", "ok")
    return redirect(url_for("pratica", codice=codice))


@app.route("/importa-demo", methods=["POST"])
def importa_demo():
    connessione = apri()
    codice = database.importa_prenotazione(connessione, JSON_DEMO)
    database.importa_movimenti(connessione, CSV_DEMO)
    connessione.close()
    flash("Dati demo importati (senza duplicati se già presenti).", "ok")
    return redirect(url_for("pratica", codice=codice))


@app.route("/importa-prenotazione", methods=["POST"])
def importa_prenotazione():
    file = request.files.get("file_json")
    if not file or not file.filename:
        flash("Scegli un file JSON di prenotazione.", "errore")
        return redirect(url_for("home"))
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tmp:
        file.save(tmp.name)
        percorso = tmp.name
    connessione = apri()
    try:
        codice = database.importa_prenotazione(connessione, percorso)
    except (KeyError, ValueError) as errore:
        flash(f"JSON non valido: {errore}", "errore")
        connessione.close()
        return redirect(url_for("home"))
    connessione.close()
    flash(f"Prenotazione {codice} importata.", "ok")
    return redirect(url_for("pratica", codice=codice))


@app.route("/importa-movimenti", methods=["POST"])
def importa_movimenti():
    file = request.files.get("file_csv")
    if not file or not file.filename:
        flash("Scegli un file CSV di movimenti.", "errore")
        return redirect(url_for("home"))
    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as tmp:
        file.save(tmp.name)
        percorso = tmp.name
    connessione = apri()
    importati = database.importa_movimenti(connessione, percorso)
    connessione.close()
    flash(f"Movimenti importati: {importati} nuovi.", "ok")
    return redirect(request.referrer or url_for("home"))


# ----------------------------------------------------------------- catalogo

@app.route("/catalogo")
def catalogo():
    connessione = apri()
    servizi = database.leggi_catalogo(connessione)
    connessione.close()
    return render_template("catalogo.html", servizi=servizi)


@app.route("/catalogo/salva", methods=["POST"])
def salva_catalogo():
    connessione = apri()
    servizio_id = request.form.get("id") or None
    try:
        database.salva_servizio_catalogo(
            connessione,
            request.form["nome"].strip(),
            request.form.get("descrizione", "").strip(),
            euro_in_centesimi(request.form["prezzo"]),
            int(servizio_id) if servizio_id else None)
        flash("Servizio salvato nel catalogo.", "ok")
    except sqlite3.IntegrityError:
        flash("Esiste già un servizio con questo nome.", "errore")
    connessione.close()
    return redirect(url_for("catalogo"))


@app.route("/catalogo/<int:servizio_id>/elimina", methods=["POST"])
def elimina_catalogo(servizio_id):
    connessione = apri()
    database.elimina_servizio_catalogo(connessione, servizio_id)
    connessione.close()
    flash("Servizio tolto dal catalogo; le quote già composte non cambiano.",
          "ok")
    return redirect(url_for("catalogo"))


# ------------------------------------------------------------------ pratica

@app.route("/pratica/<codice>")
def pratica(codice):
    connessione = apri()
    dati = database.leggi_pratica(connessione, codice)
    if dati is None:
        connessione.close()
        abort(404)
    catalogo_servizi = database.leggi_catalogo(connessione)

    # Simulatore: anteprima di imputazione senza salvare nulla.
    simulazione = None
    partecipante_id = request.args.get("simula_partecipante")
    importo = request.args.get("simula_importo", "").strip()
    if partecipante_id and importo:
        simulazione = {
            "partecipante_id": int(partecipante_id),
            "importo": euro_in_centesimi(importo),
            "righe": database.simula_pagamento(
                connessione, int(partecipante_id),
                euro_in_centesimi(importo)),
        }
    connessione.close()
    return render_template("pratica.html", pratica=dati,
                           catalogo=catalogo_servizi,
                           simulazione=simulazione)


@app.route("/pratica/<codice>/partecipanti", methods=["POST"])
def aggiungi_partecipante(codice):
    connessione = apri()
    nome = request.form.get("nome", "").strip()
    if nome:
        database.aggiungi_partecipante(
            connessione, codice, nome, servizi_scelti_dal_form(connessione))
        flash(f"Partecipante {nome} aggiunto: quota e rate calcolate.", "ok")
    connessione.close()
    return redirect(url_for("pratica", codice=codice))


@app.route("/pratica/<codice>/partecipanti/<int:partecipante_id>/servizi",
           methods=["POST"])
def aggiungi_servizio(codice, partecipante_id):
    connessione = apri()
    for catalogo_id, nome, importo in servizi_scelti_dal_form(connessione):
        database.aggiungi_servizio(
            connessione, partecipante_id, catalogo_id, nome, importo)
    connessione.close()
    flash("Servizi aggiunti: quota, rate e residui ricalcolati.", "ok")
    return redirect(url_for("pratica", codice=codice))


@app.route("/pratica/<codice>/servizi/<int:servizio_id>/rimuovi",
           methods=["POST"])
def rimuovi_servizio(codice, servizio_id):
    connessione = apri()
    database.rimuovi_servizio(connessione, servizio_id)
    connessione.close()
    flash("Servizio rimosso: quota, rate e residui ricalcolati.", "ok")
    return redirect(url_for("pratica", codice=codice))


@app.route("/pratica/<codice>/pagamenti", methods=["POST"])
def registra_pagamento(codice):
    connessione = apri()
    partecipante_id = request.form.get("partecipante_id") or None
    database.registra_pagamento(
        connessione, codice,
        int(partecipante_id) if partecipante_id else None,
        request.form["data"],
        euro_in_centesimi(request.form["importo"]),
        request.form.get("causale", "").strip()
        or f"{codice} bonifico registrato a mano")
    connessione.close()
    flash("Bonifico registrato e imputato alle rate in ordine di scadenza.",
          "ok")
    return redirect(url_for("pratica", codice=codice))


@app.route("/pratica/<codice>/pagamenti/<id_movimento>/elimina",
           methods=["POST"])
def elimina_pagamento(codice, id_movimento):
    connessione = apri()
    database.elimina_pagamento(connessione, id_movimento)
    connessione.close()
    flash("Pagamento eliminato: imputazioni e residui ricalcolati.", "ok")
    return redirect(url_for("pratica", codice=codice))


if __name__ == "__main__":
    app.run(debug=True)

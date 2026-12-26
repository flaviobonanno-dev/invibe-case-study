"""Salvataggio e lettura dei dati su SQLite (libreria standard).

Le tabelle rispecchiano le entità descritte nel README: pratiche con
il loro piano rate, partecipanti, catalogo dei servizi scegliibili
dalla UI, servizi acquistati, rate, pagamenti e imputazioni (quanto
di ogni pagamento copre ciascuna rata).

Regola centrale dell'interattività: quando i servizi di un
partecipante cambiano, la quota cambia, quindi le rate vengono
ricalcolate dal piano della pratica e i pagamenti già registrati
vengono re-imputati in ordine di scadenza. I risultati dipendono
sempre dalle scelte fatte nella UI, mai da numeri salvati a parte.
"""

import csv
import json
import os
import sqlite3
import uuid

from gestionale import calcola_rate, euro_in_centesimi, imputa_pagamento

BASE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(BASE, "schema.sql"), encoding="utf-8") as _file:
    SCHEMA = _file.read()

# Listino iniziale: l'operatore può modificarlo dalla pagina Catalogo.
CATALOGO_INIZIALE = [
    ("Pacchetto viaggio", "Volo e soggiorno del turno", 35000),
    ("Navetta aeroporto", "Trasferimento andata e ritorno", 10000),
    ("Assicurazione annullamento", "Copertura in caso di rinuncia", 4500),
    ("Bagaglio extra", "Valigia aggiuntiva in stiva", 6000),
    ("Escursione in barca", "Gita di una giornata con pranzo", 7500),
    ("Camera singola", "Supplemento per camera singola", 12000),
]


def apri_database(percorso):
    connessione = sqlite3.connect(percorso)
    connessione.row_factory = sqlite3.Row
    connessione.executescript(SCHEMA)
    if not connessione.execute("SELECT 1 FROM catalogo_servizi").fetchone():
        connessione.executemany(
            "INSERT INTO catalogo_servizi (nome, descrizione, prezzo_centesimi)"
            " VALUES (?, ?, ?)",
            CATALOGO_INIZIALE,
        )
        connessione.commit()
    return connessione


# ---------------------------------------------------------------- catalogo

def leggi_catalogo(connessione):
    return [dict(r) for r in connessione.execute(
        "SELECT * FROM catalogo_servizi ORDER BY nome")]


def salva_servizio_catalogo(connessione, nome, descrizione, prezzo_centesimi,
                            servizio_id=None):
    if servizio_id:
        connessione.execute(
            "UPDATE catalogo_servizi SET nome=?, descrizione=?,"
            " prezzo_centesimi=? WHERE id=?",
            (nome, descrizione, prezzo_centesimi, servizio_id))
    else:
        connessione.execute(
            "INSERT INTO catalogo_servizi (nome, descrizione, prezzo_centesimi)"
            " VALUES (?, ?, ?)", (nome, descrizione, prezzo_centesimi))
    connessione.commit()


def elimina_servizio_catalogo(connessione, servizio_id):
    # I servizi già acquistati restano: sono copie con nome e importo propri.
    connessione.execute(
        "UPDATE servizi SET catalogo_id=NULL WHERE catalogo_id=?", (servizio_id,))
    connessione.execute(
        "DELETE FROM catalogo_servizi WHERE id=?", (servizio_id,))
    connessione.commit()


# ---------------------------------------------------------------- pratiche

def crea_pratica(connessione, codice, iban_virtuale, destinazione, piano):
    """Crea una pratica con il piano rate scelto nella UI.

    `piano` è una lista di (percentuale, scadenza); le percentuali
    devono sommare a 100.
    """
    if sum(p for p, _ in piano) != 100:
        raise ValueError("Le percentuali delle rate devono sommare a 100.")
    connessione.execute(
        "INSERT INTO pratiche (codice, iban_virtuale, destinazione)"
        " VALUES (?, ?, ?)", (codice, iban_virtuale, destinazione))
    for numero, (percentuale, scadenza) in enumerate(piano, start=1):
        connessione.execute(
            "INSERT INTO piano_rate (pratica_codice, numero, percentuale,"
            " scadenza) VALUES (?, ?, ?, ?)",
            (codice, numero, percentuale, scadenza))
    connessione.commit()
    return codice


def piano_della_pratica(connessione, codice):
    piano = connessione.execute(
        "SELECT percentuale, scadenza FROM piano_rate"
        " WHERE pratica_codice=? ORDER BY numero", (codice,)).fetchall()
    if piano:
        return [(r["percentuale"], r["scadenza"]) for r in piano]
    # Pratiche importate prima del piano salvato: 40/30/30 di consegna.
    return [(40, "2026-12-15"), (30, "2027-02-15"), (30, "2027-04-15")]


def elenco_pratiche(connessione, ricerca="", stato=""):
    """Pratiche con totali calcolati, filtrabili per testo e stato."""
    elenco = []
    for pratica in connessione.execute(
            "SELECT * FROM pratiche ORDER BY codice"):
        dati = leggi_pratica(connessione, pratica["codice"])
        if ricerca and ricerca.lower() not in (
                dati["codice"] + " " + (dati["destinazione"] or "")).lower():
            continue
        if dati["totale_dovuto"] == 0 or dati["totale_pagato"] == 0:
            stato_pratica = "da_pagare"
        elif dati["totale_residuo"] <= 0:
            stato_pratica = "saldata"
        else:
            stato_pratica = "parziale"
        if stato and stato != stato_pratica:
            continue
        dati["stato"] = stato_pratica
        dati["numero_partecipanti"] = len(dati["partecipanti"])
        elenco.append(dati)
    return elenco


# ------------------------------------------------------------ partecipanti

def aggiungi_partecipante(connessione, codice_pratica, nome, servizi_scelti):
    """Aggiunge un partecipante con i servizi scelti dalla UI.

    `servizi_scelti` è una lista di (catalogo_id, nome, importo_centesimi):
    l'importo può differire dal listino se l'operatore lo corregge.
    """
    cursore = connessione.execute(
        "INSERT INTO partecipanti (pratica_codice, nome) VALUES (?, ?)",
        (codice_pratica, nome))
    partecipante_id = cursore.lastrowid
    for catalogo_id, nome_servizio, importo in servizi_scelti:
        connessione.execute(
            "INSERT INTO servizi (partecipante_id, catalogo_id, nome,"
            " importo_centesimi) VALUES (?, ?, ?, ?)",
            (partecipante_id, catalogo_id, nome_servizio, importo))
    piano = piano_della_pratica(connessione, codice_pratica)
    for numero, (_, scadenza) in enumerate(piano, start=1):
        connessione.execute(
            "INSERT INTO rate (partecipante_id, numero, scadenza,"
            " importo_centesimi) VALUES (?, ?, ?, 0)",
            (partecipante_id, numero, scadenza))
    connessione.commit()
    ricalcola_partecipante(connessione, partecipante_id)
    return partecipante_id


def aggiungi_servizio(connessione, partecipante_id, catalogo_id, nome, importo):
    connessione.execute(
        "INSERT INTO servizi (partecipante_id, catalogo_id, nome,"
        " importo_centesimi) VALUES (?, ?, ?, ?)",
        (partecipante_id, catalogo_id, nome, importo))
    connessione.commit()
    ricalcola_partecipante(connessione, partecipante_id)


def rimuovi_servizio(connessione, servizio_id):
    riga = connessione.execute(
        "SELECT partecipante_id FROM servizi WHERE id=?",
        (servizio_id,)).fetchone()
    if riga is None:
        return None
    connessione.execute("DELETE FROM servizi WHERE id=?", (servizio_id,))
    connessione.commit()
    ricalcola_partecipante(connessione, riga["partecipante_id"])
    return riga["partecipante_id"]


def ricalcola_partecipante(connessione, partecipante_id):
    """Riallinea rate e imputazioni alla quota attuale.

    La quota è la somma dei servizi scelti; le rate la dividono
    secondo il piano della pratica. I pagamenti già registrati
    vengono re-imputati in ordine di scadenza, così aggiungere o
    togliere un servizio dopo un pagamento lascia residui coerenti.
    """
    partecipante = connessione.execute(
        "SELECT pratica_codice FROM partecipanti WHERE id=?",
        (partecipante_id,)).fetchone()
    quota = connessione.execute(
        "SELECT COALESCE(SUM(importo_centesimi), 0) AS totale FROM servizi"
        " WHERE partecipante_id=?", (partecipante_id,)).fetchone()["totale"]
    piano = piano_della_pratica(connessione, partecipante["pratica_codice"])
    importi = calcola_rate(quota, [p for p, _ in piano])

    rate = connessione.execute(
        "SELECT id FROM rate WHERE partecipante_id=? ORDER BY numero",
        (partecipante_id,)).fetchall()
    for rata, importo in zip(rate, importi):
        connessione.execute(
            "UPDATE rate SET importo_centesimi=? WHERE id=?",
            (importo, rata["id"]))

    # Re-imputazione: si azzerano le imputazioni del partecipante e
    # si riapplicano i suoi pagamenti, dal più vecchio, sulle nuove rate.
    connessione.execute(
        "DELETE FROM imputazioni WHERE rata_id IN"
        " (SELECT id FROM rate WHERE partecipante_id=?)", (partecipante_id,))
    residui = list(importi)
    pagamenti = connessione.execute(
        "SELECT id_movimento, importo_centesimi FROM pagamenti"
        " WHERE partecipante_id=? ORDER BY data, id_movimento",
        (partecipante_id,)).fetchall()
    for pagamento in pagamenti:
        quote = imputa_pagamento(residui, pagamento["importo_centesimi"])
        for rata, quota_su_rata in zip(rate, quote):
            if quota_su_rata > 0:
                connessione.execute(
                    "INSERT INTO imputazioni (pagamento_id, rata_id,"
                    " importo_centesimi) VALUES (?, ?, ?)",
                    (pagamento["id_movimento"], rata["id"], quota_su_rata))
        residui = [r - q for r, q in zip(residui, quote)]
    connessione.commit()


def simula_pagamento(connessione, partecipante_id, importo_centesimi):
    """Anteprima senza salvare: come si imputerebbe un bonifico ora."""
    rate = connessione.execute(
        "SELECT r.numero, r.scadenza, r.importo_centesimi AS dovuto,"
        " COALESCE(SUM(i.importo_centesimi), 0) AS pagato FROM rate r"
        " LEFT JOIN imputazioni i ON i.rata_id = r.id"
        " WHERE r.partecipante_id=? GROUP BY r.id ORDER BY r.numero",
        (partecipante_id,)).fetchall()
    residui = [r["dovuto"] - r["pagato"] for r in rate]
    quote = imputa_pagamento(residui, importo_centesimi)
    return [{
        "numero": r["numero"], "scadenza": r["scadenza"],
        "residuo_prima": residuo, "quota_bonifico": quota,
        "residuo_dopo": residuo - quota,
    } for r, residuo, quota in zip(rate, residui, quote)]


# ---------------------------------------------------------------- pagamenti

def registra_pagamento(connessione, codice_pratica, partecipante_id, data,
                       importo_centesimi, causale):
    """Bonifico registrato a mano dalla UI, imputato subito."""
    id_movimento = "MAN-" + uuid.uuid4().hex[:8].upper()
    connessione.execute(
        "INSERT INTO pagamenti (id_movimento, data, pratica_codice,"
        " partecipante_id, importo_centesimi, causale)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (id_movimento, data, codice_pratica, partecipante_id,
         importo_centesimi, causale))
    connessione.commit()
    if partecipante_id:
        ricalcola_partecipante(connessione, partecipante_id)
    return id_movimento


def elimina_pagamento(connessione, id_movimento):
    riga = connessione.execute(
        "SELECT partecipante_id FROM pagamenti WHERE id_movimento=?",
        (id_movimento,)).fetchone()
    if riga is None:
        return
    connessione.execute(
        "DELETE FROM imputazioni WHERE pagamento_id=?", (id_movimento,))
    connessione.execute(
        "DELETE FROM pagamenti WHERE id_movimento=?", (id_movimento,))
    connessione.commit()
    if riga["partecipante_id"]:
        ricalcola_partecipante(connessione, riga["partecipante_id"])


# ------------------------------------------------------------------- import

def importa_prenotazione(connessione, percorso_json):
    """Legge il JSON della prenotazione e salva pratica, piano rate,
    partecipanti, servizi e rate. Se la pratica esiste già non fa
    nulla, così l'importazione si può ripetere senza duplicare."""
    with open(percorso_json, encoding="utf-8") as file:
        dati = json.load(file)

    codice = dati["practice_id"]
    if connessione.execute(
        "SELECT 1 FROM pratiche WHERE codice = ?", (codice,)
    ).fetchone():
        return codice

    piano = [(rata["percent"], rata["due_date"])
             for rata in dati["installments"]]
    crea_pratica(connessione, codice, dati["virtual_iban"],
                 dati.get("destination"), piano)

    for partecipante in dati["participants"]:
        nome = partecipante["first_name"] + " " + partecipante["last_name"]
        servizi = [(None, s["name"], euro_in_centesimi(s["amount_eur"]))
                   for s in partecipante["services"]]
        aggiungi_partecipante(connessione, codice, nome, servizi)
    return codice


def importa_movimenti(connessione, percorso_csv):
    """Legge il CSV dei movimenti bancari e imputa ogni bonifico.

    L'IBAN virtuale individua la pratica; nella causale, il numero
    pratica e il nome individuano il partecipante. Un movimento già
    importato (stesso id) viene saltato. Se il partecipante non si
    riconosce, il pagamento resta salvato ma non attribuito.
    Restituisce quanti movimenti nuovi sono stati importati.
    """
    with open(percorso_csv, newline="", encoding="utf-8") as file:
        movimenti = list(csv.DictReader(file))

    importati = 0
    for movimento in movimenti:
        if connessione.execute(
            "SELECT 1 FROM pagamenti WHERE id_movimento = ?",
            (movimento["id_movimento"],),
        ).fetchone():
            continue

        pratica = connessione.execute(
            "SELECT codice FROM pratiche WHERE iban_virtuale = ?",
            (movimento["iban_virtuale"],),
        ).fetchone()
        codice_pratica = pratica["codice"] if pratica else None

        partecipante_id = None
        if codice_pratica and codice_pratica in movimento["causale"]:
            for partecipante in connessione.execute(
                "SELECT id, nome FROM partecipanti WHERE pratica_codice = ?",
                (codice_pratica,),
            ):
                if partecipante["nome"] in movimento["causale"]:
                    partecipante_id = partecipante["id"]
                    break

        connessione.execute(
            "INSERT INTO pagamenti (id_movimento, data, pratica_codice,"
            " partecipante_id, importo_centesimi, causale)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (movimento["id_movimento"], movimento["data"], codice_pratica,
             partecipante_id, euro_in_centesimi(movimento["importo"]),
             movimento["causale"]))
        connessione.commit()
        importati += 1
        if partecipante_id is not None:
            ricalcola_partecipante(connessione, partecipante_id)
    return importati


# ------------------------------------------------------------------ lettura

def leggi_pratica(connessione, codice):
    """Tutto ciò che serve alla schermata della pratica: partecipanti
    con servizi, quota, rate (dovuto/pagato/residuo), movimenti e
    totali. I totali sono sempre somme dei valori individuali."""
    pratica = connessione.execute(
        "SELECT * FROM pratiche WHERE codice = ?", (codice,)
    ).fetchone()
    if pratica is None:
        return None

    partecipanti = []
    for partecipante in connessione.execute(
        "SELECT * FROM partecipanti WHERE pratica_codice = ? ORDER BY id",
        (codice,),
    ):
        servizi = connessione.execute(
            "SELECT id, catalogo_id, nome, importo_centesimi FROM servizi"
            " WHERE partecipante_id = ? ORDER BY id",
            (partecipante["id"],),
        ).fetchall()
        quota = sum(s["importo_centesimi"] for s in servizi)

        rate = []
        for rata in connessione.execute(
            "SELECT r.numero, r.scadenza, r.importo_centesimi AS dovuto,"
            " COALESCE(SUM(i.importo_centesimi), 0) AS pagato"
            " FROM rate r LEFT JOIN imputazioni i ON i.rata_id = r.id"
            " WHERE r.partecipante_id = ? GROUP BY r.id ORDER BY r.numero",
            (partecipante["id"],),
        ):
            rate.append({
                "numero": rata["numero"],
                "scadenza": rata["scadenza"],
                "dovuto": rata["dovuto"],
                "pagato": rata["pagato"],
                "residuo": rata["dovuto"] - rata["pagato"],
            })

        pagato = sum(r["pagato"] for r in rate)
        partecipanti.append({
            "id": partecipante["id"],
            "nome": partecipante["nome"],
            "servizi": [dict(s) for s in servizi],
            "quota": quota,
            "rate": rate,
            "pagato": pagato,
            "residuo": quota - pagato,
        })

    movimenti = connessione.execute(
        "SELECT p.id_movimento, p.data, p.importo_centesimi, p.causale,"
        " p.partecipante_id, pa.nome AS partecipante FROM pagamenti p"
        " LEFT JOIN partecipanti pa ON pa.id = p.partecipante_id"
        " WHERE p.pratica_codice = ? ORDER BY p.data, p.id_movimento",
        (codice,),
    ).fetchall()

    totale_dovuto = sum(p["quota"] for p in partecipanti)
    totale_pagato = sum(p["pagato"] for p in partecipanti)
    return {
        "codice": pratica["codice"],
        "iban_virtuale": pratica["iban_virtuale"],
        "destinazione": pratica["destinazione"],
        "piano": piano_della_pratica(connessione, codice),
        "partecipanti": partecipanti,
        "movimenti": [dict(m) for m in movimenti],
        "totale_dovuto": totale_dovuto,
        "totale_pagato": totale_pagato,
        "totale_residuo": totale_dovuto - totale_pagato,
    }

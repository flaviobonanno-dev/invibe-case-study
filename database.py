"""Salvataggio e lettura dei dati su SQLite (libreria standard).

Le tabelle rispecchiano le entità descritte nel README:
pratiche, partecipanti, servizi, rate, pagamenti e imputazioni
(quanto di ogni pagamento copre ciascuna rata).
"""

import csv
import json
import os
import sqlite3

from gestionale import calcola_rate, euro_in_centesimi, imputa_pagamento

BASE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(BASE, "schema.sql"), encoding="utf-8") as _file:
    SCHEMA = _file.read()


def apri_database(percorso):
    connessione = sqlite3.connect(percorso)
    connessione.row_factory = sqlite3.Row
    connessione.executescript(SCHEMA)
    return connessione


def importa_prenotazione(connessione, percorso_json):
    """Legge il JSON della prenotazione e salva pratica, partecipanti,
    servizi e rate. Se la pratica esiste già non fa nulla, così
    l'importazione si può ripetere senza duplicare i dati."""
    with open(percorso_json, encoding="utf-8") as file:
        dati = json.load(file)

    codice = dati["practice_id"]
    if connessione.execute(
        "SELECT 1 FROM pratiche WHERE codice = ?", (codice,)
    ).fetchone():
        return codice

    connessione.execute(
        "INSERT INTO pratiche (codice, iban_virtuale, destinazione) VALUES (?, ?, ?)",
        (codice, dati["virtual_iban"], dati.get("destination")),
    )

    percentuali = [rata["percent"] for rata in dati["installments"]]
    scadenze = [rata["due_date"] for rata in dati["installments"]]

    for partecipante in dati["participants"]:
        nome = partecipante["first_name"] + " " + partecipante["last_name"]
        cursore = connessione.execute(
            "INSERT INTO partecipanti (pratica_codice, nome) VALUES (?, ?)",
            (codice, nome),
        )
        partecipante_id = cursore.lastrowid

        quota = 0
        for servizio in partecipante["services"]:
            importo = euro_in_centesimi(servizio["amount_eur"])
            quota += importo
            connessione.execute(
                "INSERT INTO servizi (partecipante_id, nome, importo_centesimi)"
                " VALUES (?, ?, ?)",
                (partecipante_id, servizio["name"], importo),
            )

        # La quota è la somma dei servizi; le rate la dividono 40/30/30.
        for numero, (importo_rata, scadenza) in enumerate(
            zip(calcola_rate(quota, percentuali), scadenze), start=1
        ):
            connessione.execute(
                "INSERT INTO rate (partecipante_id, numero, scadenza,"
                " importo_centesimi) VALUES (?, ?, ?, ?)",
                (partecipante_id, numero, scadenza, importo_rata),
            )

    connessione.commit()
    return codice


def importa_movimenti(connessione, percorso_csv):
    """Legge il CSV dei movimenti bancari e imputa ogni bonifico.

    L'IBAN virtuale individua la pratica; nella causale, il numero
    pratica e il nome individuano il partecipante. Un movimento già
    importato (stesso id) viene saltato. Se il partecipante non si
    riconosce, il pagamento resta salvato ma non attribuito.
    """
    with open(percorso_csv, newline="", encoding="utf-8") as file:
        movimenti = list(csv.DictReader(file))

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

        importo = euro_in_centesimi(movimento["importo"])
        connessione.execute(
            "INSERT INTO pagamenti (id_movimento, data, pratica_codice,"
            " partecipante_id, importo_centesimi, causale)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                movimento["id_movimento"],
                movimento["data"],
                codice_pratica,
                partecipante_id,
                importo,
                movimento["causale"],
            ),
        )

        if partecipante_id is not None:
            rate = connessione.execute(
                "SELECT r.id, r.importo_centesimi - COALESCE(SUM(i.importo_centesimi), 0)"
                " AS residuo FROM rate r"
                " LEFT JOIN imputazioni i ON i.rata_id = r.id"
                " WHERE r.partecipante_id = ?"
                " GROUP BY r.id ORDER BY r.scadenza",
                (partecipante_id,),
            ).fetchall()
            imputazioni = imputa_pagamento(
                [rata["residuo"] for rata in rate], importo
            )
            for rata, quota_su_rata in zip(rate, imputazioni):
                if quota_su_rata > 0:
                    connessione.execute(
                        "INSERT INTO imputazioni (pagamento_id, rata_id,"
                        " importo_centesimi) VALUES (?, ?, ?)",
                        (movimento["id_movimento"], rata["id"], quota_su_rata),
                    )

    connessione.commit()


def leggi_pratica(connessione, codice):
    """Restituisce tutto ciò che serve alla schermata di consultazione:
    partecipanti con servizi, quota, rate (dovuto/pagato/residuo),
    movimenti attribuiti e totali. I totali sono sempre somme dei
    valori individuali, mai numeri salvati a parte."""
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
            "SELECT nome, importo_centesimi FROM servizi"
            " WHERE partecipante_id = ? ORDER BY id",
            (partecipante["id"],),
        ).fetchall()
        quota = sum(servizio["importo_centesimi"] for servizio in servizi)

        rate = []
        for rata in connessione.execute(
            "SELECT r.numero, r.scadenza, r.importo_centesimi AS dovuto,"
            " COALESCE(SUM(i.importo_centesimi), 0) AS pagato"
            " FROM rate r LEFT JOIN imputazioni i ON i.rata_id = r.id"
            " WHERE r.partecipante_id = ? GROUP BY r.id ORDER BY r.numero",
            (partecipante["id"],),
        ):
            rate.append(
                {
                    "numero": rata["numero"],
                    "scadenza": rata["scadenza"],
                    "dovuto": rata["dovuto"],
                    "pagato": rata["pagato"],
                    "residuo": rata["dovuto"] - rata["pagato"],
                }
            )

        pagato = sum(rata["pagato"] for rata in rate)
        partecipanti.append(
            {
                "nome": partecipante["nome"],
                "servizi": [dict(servizio) for servizio in servizi],
                "quota": quota,
                "rate": rate,
                "pagato": pagato,
                "residuo": quota - pagato,
            }
        )

    movimenti = connessione.execute(
        "SELECT p.id_movimento, p.data, p.importo_centesimi, p.causale,"
        " pa.nome AS partecipante FROM pagamenti p"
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
        "partecipanti": partecipanti,
        "movimenti": [dict(movimento) for movimento in movimenti],
        "totale_dovuto": totale_dovuto,
        "totale_pagato": totale_pagato,
        "totale_residuo": totale_dovuto - totale_pagato,
    }

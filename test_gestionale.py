"""Test sui numeri attesi dalla consegna, con i dati demo forniti.

Si eseguono con: python3 -m unittest -v
"""

import os
import tempfile
import unittest

import database
from gestionale import calcola_rate, euro_in_centesimi, imputa_pagamento

BASE = os.path.dirname(os.path.abspath(__file__))
JSON_DEMO = os.path.join(BASE, "data", "prenotazione_demo.json")
CSV_DEMO = os.path.join(BASE, "data", "movimenti_bancari_demo.csv")


class TestRegole(unittest.TestCase):
    def test_rate_40_30_30(self):
        self.assertEqual(calcola_rate(45000, [40, 30, 30]), [18000, 13500, 13500])
        self.assertEqual(calcola_rate(35000, [40, 30, 30]), [14000, 10500, 10500])

    def test_ultima_rata_assorbe_arrotondamento(self):
        rate = calcola_rate(10001, [40, 30, 30])
        self.assertEqual(sum(rate), 10001)

    def test_imputazione_con_eccedenza(self):
        # Bonifico più alto della prima rata: il resto va sulla seconda.
        self.assertEqual(
            imputa_pagamento([18000, 13500, 13500], 20000), [18000, 2000, 0]
        )

    def test_euro_in_centesimi(self):
        self.assertEqual(euro_in_centesimi("350.00"), 35000)
        self.assertEqual(euro_in_centesimi("150"), 15000)


class TestDatiDemo(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        percorso_db = os.path.join(self.cartella.name, "test.db")
        self.connessione = database.apri_database(percorso_db)
        database.importa_prenotazione(self.connessione, JSON_DEMO)
        database.importa_movimenti(self.connessione, CSV_DEMO)
        self.pratica = database.leggi_pratica(self.connessione, "CASE-1001")

    def tearDown(self):
        self.connessione.close()
        self.cartella.cleanup()

    def test_quote_e_rate(self):
        mario, giulia = self.pratica["partecipanti"]
        self.assertEqual(mario["quota"], 45000)
        self.assertEqual([r["dovuto"] for r in mario["rate"]], [18000, 13500, 13500])
        self.assertEqual(giulia["quota"], 35000)
        self.assertEqual([r["dovuto"] for r in giulia["rate"]], [14000, 10500, 10500])
        scadenze = [r["scadenza"] for r in mario["rate"]]
        self.assertEqual(scadenze, ["2026-12-15", "2027-02-15", "2027-04-15"])

    def test_pagamenti_e_residui(self):
        mario, giulia = self.pratica["partecipanti"]
        self.assertEqual((mario["pagato"], mario["residuo"]), (15000, 30000))
        self.assertEqual(mario["rate"][0]["residuo"], 3000)
        self.assertEqual((giulia["pagato"], giulia["residuo"]), (10000, 25000))
        self.assertEqual(giulia["rate"][0]["residuo"], 4000)

    def test_riepilogo_numeri_attesi(self):
        # Stampa la tabella del README, cosi l'output dei test
        # mostra gli stessi numeri che dichiara la consegna.
        print("\nRisultati con i dati demo (pratica CASE-1001):")
        for partecipante in self.pratica["partecipanti"]:
            rate = " / ".join(
                f"{r['dovuto'] / 100:.0f}" for r in partecipante["rate"])
            print(f"  {partecipante['nome']}: quota "
                  f"{partecipante['quota'] / 100:.0f} EUR, rate {rate} EUR, "
                  f"pagato {partecipante['pagato'] / 100:.0f} EUR, "
                  f"residuo {partecipante['residuo'] / 100:.0f} EUR "
                  f"(rata 1 residuo "
                  f"{partecipante['rate'][0]['residuo'] / 100:.0f} EUR)")
        print(f"  Pratica: dovuto {self.pratica['totale_dovuto'] / 100:.0f} EUR, "
              f"pagato {self.pratica['totale_pagato'] / 100:.0f} EUR, "
              f"residuo {self.pratica['totale_residuo'] / 100:.0f} EUR")

    def test_totali_pratica(self):
        self.assertEqual(self.pratica["totale_dovuto"], 80000)
        self.assertEqual(self.pratica["totale_pagato"], 25000)
        self.assertEqual(self.pratica["totale_residuo"], 55000)

    def test_reimportazione_senza_duplicati(self):
        database.importa_prenotazione(self.connessione, JSON_DEMO)
        database.importa_movimenti(self.connessione, CSV_DEMO)
        pratica = database.leggi_pratica(self.connessione, "CASE-1001")
        self.assertEqual(pratica["totale_pagato"], 25000)
        self.assertEqual(len(pratica["movimenti"]), 2)


class TestInterattivo(unittest.TestCase):
    """Le scelte della UI cambiano i risultati: piano rate diverso,
    servizi aggiunti o tolti dopo un pagamento, bonifico manuale."""

    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.connessione = database.apri_database(
            os.path.join(self.cartella.name, "test.db"))
        # Piano scelto dall'operatore: 50/25/25, non il 40/30/30 demo.
        database.crea_pratica(
            self.connessione, "CASE-2000", "DEMO-IBAN-2000", "Creta",
            [(50, "2027-01-15"), (25, "2027-03-15"), (25, "2027-05-15")])
        catalogo = {s["nome"]: s
                    for s in database.leggi_catalogo(self.connessione)}
        self.catalogo = catalogo
        pacchetto = catalogo["Pacchetto viaggio"]
        self.partecipante_id = database.aggiungi_partecipante(
            self.connessione, "CASE-2000", "Anna Verdi",
            [(pacchetto["id"], pacchetto["nome"],
              pacchetto["prezzo_centesimi"])])

    def tearDown(self):
        self.connessione.close()
        self.cartella.cleanup()

    def leggi(self):
        return database.leggi_pratica(
            self.connessione, "CASE-2000")["partecipanti"][0]

    def test_piano_rate_scelto(self):
        anna = self.leggi()
        self.assertEqual(anna["quota"], 35000)
        self.assertEqual([r["dovuto"] for r in anna["rate"]],
                         [17500, 8750, 8750])

    def test_aggiungere_servizio_dopo_pagamento_ricalcola(self):
        database.registra_pagamento(
            self.connessione, "CASE-2000", self.partecipante_id,
            "2027-01-10", 17500, "CASE-2000 Anna Verdi")
        self.assertEqual(self.leggi()["rate"][0]["residuo"], 0)

        navetta = self.catalogo["Navetta aeroporto"]
        database.aggiungi_servizio(
            self.connessione, self.partecipante_id, navetta["id"],
            navetta["nome"], navetta["prezzo_centesimi"])
        anna = self.leggi()
        # Quota 450: rate 225/112,50/112,50; i 175 pagati restano
        # imputati alla prima rata, il cui residuo torna a 50.
        self.assertEqual(anna["quota"], 45000)
        self.assertEqual([r["dovuto"] for r in anna["rate"]],
                         [22500, 11250, 11250])
        self.assertEqual(anna["pagato"], 17500)
        self.assertEqual(anna["rate"][0]["residuo"], 5000)
        self.assertEqual(anna["residuo"], 27500)

    def test_rimuovere_servizio_e_simulazione(self):
        navetta = self.catalogo["Navetta aeroporto"]
        database.aggiungi_servizio(
            self.connessione, self.partecipante_id, navetta["id"],
            navetta["nome"], navetta["prezzo_centesimi"])
        servizio_id = self.leggi()["servizi"][-1]["id"]
        database.rimuovi_servizio(self.connessione, servizio_id)
        self.assertEqual(self.leggi()["quota"], 35000)

        righe = database.simula_pagamento(
            self.connessione, self.partecipante_id, 20000)
        self.assertEqual([r["quota_bonifico"] for r in righe],
                         [17500, 2500, 0])
        # La simulazione non salva: il pagato resta zero.
        self.assertEqual(self.leggi()["pagato"], 0)


if __name__ == "__main__":
    unittest.main()

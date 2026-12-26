"""Test sui numeri attesi dalla consegna, con i dati demo forniti.

Si eseguono con: python3 -m unittest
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


if __name__ == "__main__":
    unittest.main()

# Case study InVibe — mini gestionale pratiche

Prototipo di un gestionale interno per viaggi di gruppo: una pratica
raccoglie i partecipanti, ogni partecipante ha servizi acquistati e
paga la propria quota in tre rate; i bonifici in arrivo sull'IBAN
virtuale della pratica vengono attribuiti al partecipante e imputati
alle sue rate in ordine di scadenza.

È una web app interattiva, non uno script che legge una cartella:
l'operatore naviga tra dashboard, catalogo servizi e pratiche,
crea pratiche scegliendo piano rate e partecipanti, compone le
quote scegliendo i servizi, registra o importa i bonifici e vede
rate, residui e totali ricalcolarsi a ogni scelta.

Stack: Python, Flask per le pagine web, SQLite (libreria standard)
per i dati. Nessun servizio esterno; i dati demo forniti si
importano con un pulsante, ma tutto il resto si crea dalla UI.

## Avvio

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 app.py
```

Poi aprire http://127.0.0.1:5000. Dalla dashboard si possono
filtrare le pratiche per testo e stato, crearne una nuova
scegliendo percentuali e scadenze delle rate e i servizi del primo
partecipante, oppure premere «Importa i dati demo» per caricare
`data/prenotazione_demo.json` e `data/movimenti_bancari_demo.csv`
(pratica CASE-1001). Prenotazioni JSON e movimenti CSV si possono
anche caricare da file. Dal catalogo servizi si gestisce il
listino; nella pratica si aggiungono partecipanti e servizi, si
registrano bonifici a mano e si simula l'imputazione di un
bonifico prima di registrarlo. I dati restano nel file `gestionale.db`, quindi
sopravvivono a refresh e riavvio. L'importazione si può ripetere:
pratica e movimenti già presenti non vengono duplicati.

Test (numeri attesi della consegna):

```bash
python3 -m unittest
```

## Struttura

- `app.py` — avvio e pagine: dashboard, catalogo servizi, pratica interattiva.
- `gestionale.py` — le regole: conversione in centesimi, calcolo delle rate, imputazione dei bonifici.
- `database.py` — schema SQLite, catalogo, creazione pratiche/partecipanti, ricalcolo di rate e imputazioni a ogni modifica, importazione di JSON e CSV.
- `templates/` — pagine HTML con layout comune, grafica essenziale.
- `data/` — i file demo forniti da InVibe.
- `test_gestionale.py` — test sulle regole e sui risultati attesi.

## Funzionalità completate (Parte A)

- **A2** — Importazione del JSON: pratica con codice e unico IBAN
  virtuale, partecipanti collegati ai servizi. Quota = somma dei
  servizi (Mario 450 €, Giulia 350 €). Rate 40/30/30 con le scadenze
  del file (15/12/2026, 15/02/2027, 15/04/2027): prima e seconda
  arrotondate al centesimo, terza come differenza, così la somma
  delle rate è sempre la quota. Totali pratica sempre come somma dei
  valori individuali (dovuto 800 €).
- **A3** — Importazione del CSV movimenti: l'IBAN virtuale individua
  la pratica, numero pratica e nome in causale individuano il
  partecipante. Ogni bonifico è imputato alle rate in ordine di
  scadenza, con l'eccedenza sulla rata successiva. Risultato demo:
  Mario pagato 150 €, residuo 300 € (prima rata residuo 30 €);
  Giulia pagato 100 €, residuo 250 € (prima rata residuo 40 €);
  pratica pagato 250 €, residuo 550 €.
- **A4** — Schermata di consultazione con pratica, partecipanti,
  servizi e quote, le tre rate di ciascuno con dovuto/pagato/residuo,
  pagato e residuo per partecipante, movimenti attribuiti e totali.
- **Ruoli senza login** — La consegna non chiede un portale di
  accesso: in alto a destra un selettore sceglie tra utente base e
  utente staff. L'utente base consulta dashboard, catalogo, quote,
  rate, residui e simulatore; creazione pratiche, importazioni,
  modifiche a servizi e listino e registrazione bonifici sono
  riservati allo staff, con controllo anche lato server (le azioni
  di gestione rifiutano l'utente base, non sono solo nascoste).
- **Interattività** — Oltre alla consultazione: dashboard con
  ricerca e filtro per stato; creazione pratica con piano rate a
  scelta (percentuali e scadenze); catalogo servizi con listino
  modificabile; composizione delle quote scegliendo i servizi (con
  prezzo correggibile e servizio extra libero); aggiunta/rimozione
  di servizi anche dopo un pagamento, con ricalcolo di quota, rate
  e re-imputazione dei pagamenti in ordine di scadenza; bonifici
  registrati a mano o importati da CSV caricato; simulatore che
  mostra come si imputerebbe un bonifico senza salvarlo.

## A1 — Entità e relazioni

- **Pratica**: codice, IBAN virtuale (uno solo per pratica),
  destinazione. Raccoglie più partecipanti e riceve i pagamenti.
- **Partecipante**: appartiene a una pratica; ha più servizi e tre
  rate. La sua quota è la somma dei servizi, non un valore salvato.
- **Catalogo servizi**: i servizi scegliibili dalla UI, con
  descrizione e prezzo di listino.
- **Servizio**: nome e importo acquistati da un partecipante; è una
  copia del momento della scelta, così un cambio di listino non
  riscrive le quote già concordate.
- **Piano rate**: percentuali e scadenze scelte per la pratica
  (40/30/30 nei dati demo, ma modificabili alla creazione).
- **Rata**: numero, scadenza, importo dovuto; appartiene a un
  partecipante. Pagato e residuo si ricavano dalle imputazioni.
- **Pagamento**: movimento bancario con id, data, importo, causale;
  appartiene a una pratica e, quando riconosciuto, a un partecipante.
- **Imputazione**: collega un pagamento a una rata indicando quanto
  di quel bonifico copre quella rata; è ciò che permette
  l'eccedenza sulle rate successive e il residuo per singola rata.
- **Utente**: chi usa il gestionale internamente (operatore InVibe).
  Nel prototipo non è implementato, perché la consegna non chiede
  login né permessi; in produzione sarebbe l'entità a cui collegare
  accessi e tracciamento delle modifiche.

Tutti gli importi sono salvati in centesimi interi per evitare
errori di arrotondamento. I totali (partecipante e pratica) sono
sempre calcolati per somma, mai salvati: così non possono
disallinearsi dai dati di dettaglio.

### Semplificazioni e limiti

- Niente login (non richiesto dalla consegna): la distinzione
  base/staff è un selettore di vista, non un'autenticazione; in
  produzione andrebbe sostituita da account veri con permessi.
- L'attribuzione del bonifico si basa su IBAN virtuale e causale con
  numero pratica e nome esatto del partecipante; un movimento non
  riconosciuto resta salvato come «non attribuito» e andrebbe gestito
  a mano da un operatore.
- Le modifiche ai servizi dopo un pagamento ricalcolano rate e
  imputazioni, ma non c'è uno storico delle variazioni: in
  produzione servirebbe tracciare chi ha cambiato cosa e quando.
- SQLite su file va bene per il prototipo; in produzione passerei a
  un database server (es. PostgreSQL) con backup e accessi controllati.
- Nessun collegamento reale con la banca: i movimenti arrivano dal CSV.

## Parte B — Rischi principali

| Rischio | Conseguenza concreta | Probabilità | Impatto | Contromisura |
|---|---|---|---|---|
| Bonifico attribuito al partecipante sbagliato o importato due volte (causale ambigua, omonimi, file ricaricato) | Un partecipante risulta pagato e un altro moroso; solleciti ingiustificati e contestazioni | Media | Alto | Id movimento univoco e importazione idempotente; attribuzione automatica solo con corrispondenza certa, gli altri movimenti in una coda di verifica manuale; IBAN virtuale per pratica e causale guidata |
| Accesso non autorizzato ai dati dei partecipanti (nomi, quote, pagamenti) | Violazione della privacy, obblighi GDPR e danno di reputazione | Media | Alto | Login con ruoli e permessi minimi, connessioni cifrate, database non esposto, backup cifrati, log degli accessi, raccolta dei soli dati necessari |
| Modifica di servizi o quota dopo l'inizio dei pagamenti | Rate già pagate non tornano più con la nuova quota; residui incoerenti e rimborsi da gestire a mano | Alta | Medio | Bloccare le modifiche a pagamenti iniziati oppure gestirle come variazioni tracciate che ricalcolano solo le rate non ancora pagate, con storico di chi ha cambiato cosa |
| Perdita o corruzione del database | Impossibile ricostruire chi ha pagato cosa proprio a ridosso della partenza | Bassa | Alto | Backup automatici e verificati, movimenti bancari conservati come fonte originale da cui reimportare, ambiente di produzione con database gestito |
| Errori di arrotondamento o di calcolo sulle rate | Differenze di centesimi tra quota e somma rate, residui che non si chiudono mai | Media | Basso | Importi in centesimi interi, ultima rata come differenza, totali sempre per somma e test automatici sui casi limite |

## Nota sull'uso dell'AI

Ho usato un assistente AI (Muse) come pair programmer: ho definito io
requisiti, modello dati e regole (quota come somma dei servizi, rate
40/30/30 con ultima rata a differenza, imputazione in ordine di
scadenza), e l'assistente ha generato una prima versione del codice
che ho rivisto e semplificato. Ho verificato il risultato con test
automatici sui numeri attesi della consegna e con prove manuali di
importazione, refresh e riavvio; tra i problemi corretti, la gestione
degli arrotondamenti in centesimi e la reimportazione senza
duplicati. Restano i limiti dichiarati sopra: niente login, attribuzione
solo con causale esatta, nessuno storico delle variazioni.

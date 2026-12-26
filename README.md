# Case study InVibe — mini gestionale pratiche

Web app interna per viaggi di gruppo: una pratica raccoglie i
partecipanti, ogni partecipante sceglie i servizi acquistati e paga
la propria quota in tre rate; i bonifici in arrivo sull'IBAN virtuale
della pratica vengono attribuiti al partecipante e imputati alle sue
rate in ordine di scadenza.

È una web app interattiva: si naviga tra dashboard, catalogo servizi
e pratiche, si creano pratiche e partecipanti scegliendo servizi e
piano rate dalla UI, si registrano o importano i bonifici e rate,
residui e totali si ricalcolano a ogni scelta. Solo dati fittizi e
strumenti gratuiti, nessun servizio esterno a pagamento.

Stack: Python, Flask per le pagine web, SQLite (libreria standard)
per i dati.

## Avvio

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 app.py
```

Poi aprire http://127.0.0.1:5000 e premere «Importa i dati demo»
(vista staff, vedi sotto): vengono caricati
`data/prenotazione_demo.json` e `data/movimenti_bancari_demo.csv` e
si apre la pratica CASE-1001. I dati restano nel file
`gestionale.db`, quindi sopravvivono a refresh e riavvio;
l'importazione si può ripetere senza duplicare pratica e movimenti.
Lo schema del database è in `schema.sql` e viene applicato
automaticamente al primo avvio: non serve uno script di
inizializzazione separato.

Risultati attesi con i dati demo, verificati dai test
(`python3 -m unittest -v`):

| | Quota | Rate 40/30/30 | Pagato | Residuo |
|---|---|---|---|---|
| Mario Rossi | 450 € (350 + 100) | 180 / 135 / 135 € | 150 € | 300 € (rata 1: 30 €) |
| Giulia Bianchi | 350 € | 140 / 105 / 105 € | 100 € | 250 € (rata 1: 40 €) |
| Pratica CASE-1001 | 800 € | 320 / 240 / 240 € | 250 € | 550 € (rata 1: 70 €) |

Scadenze: 15/12/2026, 15/02/2027, 15/04/2027. Movimenti: TX-001
150 € a Mario, TX-002 100 € a Giulia; nessuno dei due copre la
prima rata, quindi le rate 2 e 3 restano interamente dovute
(480 € in totale).

## Parte A

### A1 — Diagramma entità-relazioni (UML)

```mermaid
erDiagram
    PRATICA ||--|{ PARTECIPANTE : "raccoglie"
    PRATICA ||--|{ PIANO_RATE : "definisce"
    PRATICA ||--o{ PAGAMENTO : "riceve"
    PARTECIPANTE ||--|{ SERVIZIO : "acquista"
    PARTECIPANTE ||--|{ RATA : "paga in"
    PARTECIPANTE |o--o{ PAGAMENTO : "attribuito a"
    CATALOGO_SERVIZI |o--o{ SERVIZIO : "scelto da"
    PAGAMENTO ||--o{ IMPUTAZIONE : "ripartito in"
    RATA ||--o{ IMPUTAZIONE : "coperta da"
    UTENTE ||..o{ PRATICA : "consulta / gestisce (vista)"

    PRATICA {
        string codice PK
        string iban_virtuale UK "uno solo per pratica"
        string destinazione
    }
    PARTECIPANTE {
        int id PK
        string pratica_codice FK
        string nome
    }
    CATALOGO_SERVIZI {
        int id PK
        string nome UK
        string descrizione
        int prezzo_centesimi
    }
    SERVIZIO {
        int id PK
        int partecipante_id FK
        int catalogo_id FK "facoltativo"
        string nome "copia alla scelta"
        int importo_centesimi "copia alla scelta"
    }
    PIANO_RATE {
        string pratica_codice PK, FK
        int numero PK
        int percentuale
        date scadenza
    }
    RATA {
        int id PK
        int partecipante_id FK
        int numero
        date scadenza
        int importo_centesimi
    }
    PAGAMENTO {
        string id_movimento PK
        string pratica_codice FK
        int partecipante_id FK "null se non attribuito"
        date data
        int importo_centesimi
        string causale
    }
    IMPUTAZIONE {
        string pagamento_id PK, FK
        int rata_id PK, FK
        int importo_centesimi
    }
    UTENTE {
        string ruolo "base | staff, senza login"
    }
```

Lettura del diagramma, con cardinalità UML (1, 0..1, 1..*, 0..*):

- Una **pratica** (codice, unico IBAN virtuale, destinazione)
  raccoglie uno o più **partecipanti**, definisce il **piano rate**
  (percentuali e scadenze, 40/30/30 nei dati demo) e riceve zero o
  più **pagamenti**; i suoi totali sono la somma di quelli dei
  partecipanti, mai pagamenti cumulativi per conto di altri.
- Un **partecipante** acquista uno o più **servizi** e paga in tre
  **rate** (numero, scadenza, importo dovuto); la quota è la somma
  dei servizi, non un valore salvato. Ogni servizio è la copia di
  nome e importo al momento della scelta dal **catalogo servizi**,
  così un cambio di listino non riscrive le quote già concordate.
- Un **pagamento** (movimento con id, data, importo, causale)
  appartiene a una pratica e a zero o un partecipante: se non
  riconosciuto resta «non attribuito». L'**imputazione** è la classe
  associativa tra pagamento e rata: indica quanto di quel bonifico
  copre quella rata e permette eccedenza sulle rate successive e
  residuo per singola rata.
- L'**utente** non è un'entità persistente: la consegna non chiede
  login né permessi, quindi la relazione è tratteggiata. In alto a
  destra un selettore sceglie tra utente base (sola consultazione) e
  utente staff (gestione), con controllo anche lato server; in
  produzione diventerebbe l'entità a cui collegare account, ruoli e
  tracciamento delle modifiche.

Tutti gli importi sono salvati in centesimi interi per evitare
errori di arrotondamento. I totali di partecipante e pratica sono
sempre calcolati per somma, mai salvati: così non possono
disallinearsi dai dati di dettaglio.

### A2 — Prenotazione, quote e rate

Importazione del JSON di prenotazione (pulsante demo o caricamento
file): pratica salvata con codice e unico IBAN virtuale,
partecipanti collegati ai servizi acquistati. Quota = somma dei
servizi. Rate 40/30/30 con le scadenze del file: prima e seconda
arrotondate al centesimo, terza = quota − prima − seconda, così la
somma delle rate è sempre la quota. Totali pratica come somma di
quote e rate individuali. Dati persistenti in SQLite dopo refresh e
riavvio. Le stesse operazioni si possono fare dalla UI creando una
pratica nuova e scegliendo piano rate, partecipanti e servizi.

### A3 — Movimenti bancari e imputazione

Importazione del CSV con colonne `id_movimento, data,
iban_virtuale, importo, causale` (pulsante demo, caricamento file,
oppure registrazione manuale di un bonifico dalla pratica).
L'IBAN virtuale individua la pratica; numero pratica e nome del
partecipante in causale individuano il partecipante. Ogni bonifico
è imputato alle rate in ordine di scadenza, con l'eccedenza sulla
rata successiva; pagato e residuo si aggiornano per rata,
partecipante e pratica (per somma). Reimportare lo stesso file non
duplica i movimenti; un movimento non riconosciuto resta salvato
come «non attribuito».

### A4 — Consultazione

La schermata della pratica mostra numero pratica e IBAN virtuale,
partecipanti con servizi e quote, le tre rate di ciascuno con
scadenza, dovuto, pagato e residuo, pagato e residuo per
partecipante, movimenti attribuiti e totali della pratica. La
dashboard elenca le pratiche con ricerca e filtro per stato
(da pagare, pagate in parte, saldate) e i totali complessivi; il
catalogo mostra i servizi scegliibili con i prezzi.

Oltre alla consultazione, nella vista staff si può modificare la
pratica: aggiungere partecipanti, aggiungere o rimuovere servizi
anche dopo un pagamento (quota, rate e imputazioni si ricalcolano
in ordine di scadenza, quindi i risultati cambiano in base al
contesto), gestire il listino e simulare l'imputazione di un
bonifico prima di registrarlo. L'utente base vede le stesse
schermate in sola lettura.

### Semplificazioni e limiti

- Niente login (non richiesto): la distinzione base/staff è un
  selettore di vista, non un'autenticazione; in produzione servono
  account veri con permessi.
- Attribuzione del bonifico solo con IBAN virtuale e causale con
  numero pratica e nome esatto; gli altri movimenti restano «non
  attribuiti» in attesa di verifica manuale.
- Le modifiche ai servizi dopo un pagamento ricalcolano rate e
  imputazioni, ma non c'è uno storico delle variazioni: in
  produzione servirebbe tracciare chi ha cambiato cosa e quando.
- SQLite su file va bene per il prototipo; in produzione passerei a
  un database server (es. PostgreSQL) con backup e accessi controllati.
- Nessun collegamento reale con la banca: i movimenti arrivano dal
  CSV o dalla registrazione manuale. Nessun dato personale reale.

## Parte B — Rischi principali

| Rischio | Conseguenza concreta | Probabilità | Impatto | Contromisura |
|---|---|---|---|---|
| Bonifico attribuito al partecipante sbagliato o importato due volte (causale ambigua, omonimi, file ricaricato) | Un partecipante risulta pagato e un altro moroso; solleciti ingiustificati e contestazioni | Media | Alto | Id movimento univoco e importazione idempotente; attribuzione automatica solo con corrispondenza certa, gli altri movimenti in una coda di verifica manuale; IBAN virtuale per pratica e causale guidata |
| Accesso non autorizzato ai dati dei partecipanti (nomi, quote, pagamenti) | Violazione della privacy, obblighi GDPR e danno di reputazione | Media | Alto | Login con ruoli e permessi minimi, connessioni cifrate, database non esposto, backup cifrati, log degli accessi, raccolta dei soli dati necessari |
| Modifica di servizi o quota dopo l'inizio dei pagamenti | Rate già pagate non tornano più con la nuova quota; residui incoerenti e rimborsi da gestire a mano | Alta | Medio | Variazioni tracciate con ricalcolo di quota, rate e re-imputazione dei pagamenti in ordine di scadenza (come fa il prototipo), più storico di chi ha cambiato cosa e blocco o conferma esplicita oltre una certa soglia |
| Perdita o corruzione del database | Impossibile ricostruire chi ha pagato cosa proprio a ridosso della partenza | Bassa | Alto | Backup automatici e verificati, movimenti bancari conservati come fonte originale da cui reimportare, ambiente di produzione con database gestito |
| Errori di arrotondamento o di calcolo sulle rate | Differenze di centesimi tra quota e somma rate, residui che non si chiudono mai | Media | Basso | Importi in centesimi interi, ultima rata come differenza, totali sempre per somma e test automatici sui casi limite |

## Struttura del progetto

- `app.py` — avvio, pagine (dashboard, catalogo, pratica) e selettore di ruolo.
- `gestionale.py` — le regole: centesimi, calcolo delle rate, imputazione dei bonifici.
- `database.py` — accesso ai dati, catalogo, creazione e ricalcolo, importazione JSON/CSV.
- `schema.sql` — schema SQLite, applicato automaticamente al primo avvio.
- `templates/` — pagine HTML con layout comune, grafica essenziale.
- `data/` — i file demo forniti da InVibe.
- `test_gestionale.py` — test sulle regole, sui numeri attesi e sulle modifiche interattive.

## Nota sull'uso dell'AI

Ho usato un assistente AI (Muse) come pair programmer: ho definito
io requisiti, modello dati e regole (quota come somma dei servizi,
rate 40/30/30 con ultima rata a differenza, imputazione in ordine
di scadenza, viste base/staff senza login), e l'assistente ha
generato una prima versione del codice che ho rivisto e
semplificato. Ho verificato il risultato con test automatici sui
numeri attesi della consegna e con prove manuali di importazione,
modifica dei servizi dopo un pagamento, refresh e riavvio; tra i
problemi corretti, gli arrotondamenti in centesimi e la
reimportazione senza duplicati. Restano i limiti dichiarati sopra:
niente login vero, attribuzione solo con causale esatta, nessuno
storico delle variazioni.

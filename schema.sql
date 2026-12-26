CREATE TABLE IF NOT EXISTS pratiche (
    codice TEXT PRIMARY KEY,
    iban_virtuale TEXT NOT NULL UNIQUE,
    destinazione TEXT
);
-- Piano rate scelto per la pratica: percentuali e scadenze possono
-- cambiare da pratica a pratica, quindi stanno nel database.
CREATE TABLE IF NOT EXISTS piano_rate (
    pratica_codice TEXT NOT NULL REFERENCES pratiche(codice),
    numero INTEGER NOT NULL,
    percentuale INTEGER NOT NULL,
    scadenza TEXT NOT NULL,
    PRIMARY KEY (pratica_codice, numero)
);
CREATE TABLE IF NOT EXISTS partecipanti (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pratica_codice TEXT NOT NULL REFERENCES pratiche(codice),
    nome TEXT NOT NULL
);
-- Servizi che l'operatore può scegliere dalla UI, con il prezzo di listino.
CREATE TABLE IF NOT EXISTS catalogo_servizi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL UNIQUE,
    descrizione TEXT,
    prezzo_centesimi INTEGER NOT NULL
);
-- Servizi acquistati dal partecipante: nome e importo sono una copia
-- del momento dell'acquisto, così un cambio di listino non riscrive
-- le quote già concordate.
CREATE TABLE IF NOT EXISTS servizi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    partecipante_id INTEGER NOT NULL REFERENCES partecipanti(id),
    catalogo_id INTEGER REFERENCES catalogo_servizi(id),
    nome TEXT NOT NULL,
    importo_centesimi INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS rate (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    partecipante_id INTEGER NOT NULL REFERENCES partecipanti(id),
    numero INTEGER NOT NULL,
    scadenza TEXT NOT NULL,
    importo_centesimi INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS pagamenti (
    id_movimento TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    pratica_codice TEXT REFERENCES pratiche(codice),
    partecipante_id INTEGER REFERENCES partecipanti(id),
    importo_centesimi INTEGER NOT NULL,
    causale TEXT
);
CREATE TABLE IF NOT EXISTS imputazioni (
    pagamento_id TEXT NOT NULL REFERENCES pagamenti(id_movimento),
    rata_id INTEGER NOT NULL REFERENCES rate(id),
    importo_centesimi INTEGER NOT NULL
);

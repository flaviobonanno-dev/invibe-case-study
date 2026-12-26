CREATE TABLE IF NOT EXISTS pratiche (
    codice TEXT PRIMARY KEY,
    iban_virtuale TEXT NOT NULL UNIQUE,
    destinazione TEXT
);
CREATE TABLE IF NOT EXISTS partecipanti (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pratica_codice TEXT NOT NULL REFERENCES pratiche(codice),
    nome TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS servizi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    partecipante_id INTEGER NOT NULL REFERENCES partecipanti(id),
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

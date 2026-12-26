"""Le regole del gestionale, senza database e senza pagine web.

Tutti gli importi sono in centesimi (numeri interi), così i conti
sono esatti e non dipendono dagli arrotondamenti dei numeri decimali.
"""


def euro_in_centesimi(valore):
    """Converte un importo in euro (es. "350.00") in centesimi (35000)."""
    testo = str(valore).strip().replace(",", ".")
    if "." in testo:
        intero, decimali = testo.split(".")
        decimali = (decimali + "00")[:2]
    else:
        intero, decimali = testo, "00"
    segno = -1 if intero.startswith("-") else 1
    return segno * (abs(int(intero)) * 100 + int(decimali))


def formatta_euro(centesimi):
    """Formatta i centesimi come euro leggibili, es. 45000 -> '450,00 €'."""
    segno = "-" if centesimi < 0 else ""
    centesimi = abs(centesimi)
    return f"{segno}{centesimi // 100},{centesimi % 100:02d} €"


def calcola_rate(quota_centesimi, percentuali):
    """Divide la quota nelle rate secondo le percentuali date.

    Le prime rate sono arrotondate al centesimo; l'ultima è la
    differenza, così la somma delle rate è sempre uguale alla quota.
    Esempio: quota 45000, percentuali [40, 30, 30] -> [18000, 13500, 13500].
    """
    rate = []
    for percentuale in percentuali[:-1]:
        rata = round(quota_centesimi * percentuale / 100)
        rate.append(rata)
    rate.append(quota_centesimi - sum(rate))
    return rate


def imputa_pagamento(residui_rate, importo_centesimi):
    """Imputa un bonifico alle rate in ordine di scadenza.

    `residui_rate` è la lista di quanto resta da pagare per ogni rata,
    dalla prima scadenza all'ultima. Restituisce la lista di quanto
    del bonifico va su ciascuna rata: si copre la prima rata, e
    l'eventuale eccedenza passa alla successiva.
    Esempio: residui [18000, 13500, 13500], bonifico 20000
    -> [18000, 2000, 0].
    """
    imputazioni = []
    resto = importo_centesimi
    for residuo in residui_rate:
        quota_su_rata = min(residuo, resto)
        imputazioni.append(quota_su_rata)
        resto -= quota_su_rata
    return imputazioni

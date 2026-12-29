# Demo Donchian su Naga: report finale (29/12/2026)

Esperimento chiuso. Motore spento il 29/12/2026 per decisione di Giacomo, dopo il kill switch
delle 11:51 (ora italiana) e la verifica che non restassero posizioni né ordini.

## Riconciliazione con MT5 (29/12/2026, sola lettura)

Conto `NagaMarkets-Demo:3338599` (modalità demo), valuta EUR, saldo ed equity 8.199,01 €.

| Controllo | Database del motore | MT5 | Esito |
|---|---|---|---|
| Posizioni aperte | 0 | 0 | uguale |
| Ordini pendenti | — | 0 | nessuno |
| Posizioni chiuse | 66 trade | 66 posizioni con deal di chiusura (132 deal, 132 ordini dal 01/11) | uguale, nessun ticket mancante da una parte o dall'altra |
| Intenti FILLED | 66, tutti con ticket presente in `trades` | — | uguale |
| P&L netto (profitto + swap + commissioni) | −47,00 € | −47,00 € | uguale al centesimo, 0 trade discordanti |
| Movimenti di saldo (depositi, prelievi) | — | nessuno nel periodo | — |

Gli altri 43 intenti sono BLOCKED prima dell'invio, senza ordine al broker: posizione già aperta
sulla coppia (34, di cui 4 anche per numero massimo di posizioni), limite settimanale (12),
limite giornaliero o kill switch (5; alcune righe hanno due motivi).

## Risultato

Periodo: dal 19/11/2026 16:00 al 29/12/2026 10:38 UTC. Lotto fisso 0,01.

| Coppia | Trade | Vincenti | R netto | Media R | € netto |
|---|---|---|---|---|---|
| EURUSD | 24 | 5 | −9,89 | −0,41 | −15,67 |
| GBPUSD | 20 | 5 | −7,89 | −0,39 | −14,87 |
| USDJPY | 22 | 4 | −11,27 | −0,51 | −16,46 |
| **Totale** | **66** | **14 (21%)** | **−29,06** | **−0,44** | **−47,00** |

- Uscite: 52 a stop (−55,29 R), 14 a target (+26,23 R), nessuna uscita a tempo.
- Drawdown massimo: −29,86 R.
- Swap −1,68 €, commissioni 0.
- Slittamento medio in entrata circa 0 pip; in uscita 0,57 (EURUSD), 1,03 (GBPUSD), 0,42 (USDJPY)
  pip, concentrato sugli stop durante le notizie. Spread medio all'entrata 0,36, 1,21 e 0,90 pip.
- Fill 66 su 66, nessun esito ignoto, nessun reinvio.

## Lettura

Il risultato è coerente con lo sviluppo e la validazione (expectancy negativa, REJECTED su EURUSD e
GBPUSD): il demo ha misurato l'esecuzione, non ha trovato un vantaggio. L'esecuzione in sé ha
funzionato: riconciliazione esatta, protezioni lato broker sempre presenti, nessun ordine duplicato.

## Problemi operativi nel periodo

- Fermi senza avviso: 23/11 (3,2 ore), 7/12 (5 ore), e dal 21/12 10:26 al 29/12 08:21 (causa non
  determinata; nessuna posizione aperta lasciata senza protezione). Sono il motivo di C4.
- Le criticità di codice (C1–C6) sono in `docs/debito-tecnico.md`; C1 e C2 sono obbligatori prima di
  qualsiasi riattivazione del trading automatico.

## Stato dopo la chiusura

- Processo `fxnext demo run` terminato il 29/12/2026; `~/fxnext-avvio.sh` non lo riavvia più (serve
  `FXNEXT_DEMO=1`). Il kill switch nel database resta `on`.
- Restano attivi: terminale MT5 (aperto, nessun processo lo usa per ordini), dashboard, archivio notizie, AI in
  ombra v2, H-B.
- Codice del motore installato in `~/fxnext-demo`: identico a `main` al commit `1b960b5`.

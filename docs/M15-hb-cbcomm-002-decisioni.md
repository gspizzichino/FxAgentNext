# hb-cbcomm-002: decisioni di lettura dopo il congelamento

Il protocollo `M15-prereg-hb-cbcomm-002.md` resta congelato (sha256 in
`M15-prereg-hb-cbcomm-002.md.sha256`, non modificato). Qui sono annotate le
decisioni di Giacomo su come leggerlo in casi che il testo non prevedeva. Ogni voce
è presa **prima** di qualunque giudizio del modello sui documenti interessati.

## 1. Decisione BoJ con cambio di tasso (29/12/2026)

**Caso.** La tabella dei documenti (§ "Comunicazioni") indica per la BoJ
"Statement on Monetary Policy". Quando il tasso cambia, la BoJ pubblica lo stesso
comunicato con il titolo "Change in the Guideline for Money Market Operations"
(18/12/2026, `k261218a.pdf`). L'allegato "(Reference) Change in the Guideline …"
(`k261218b.pdf`) non è il comunicato.

**Decisione di Giacomo, 29/12/2026 11:04 UTC:** "Si si conta". Il comunicato
"Change in the Guideline for Money Market Operations" è una decisione BoJ anche per
hb-cbcomm-002, come lo "Statement on Monetary Policy". L'allegato "(Reference)"
resta escluso.

**Effetto.** Codice: `cbdocs.classify` (commit 40bdead su questo branch, 6f23749 su
`claude/project-thread-xhd2uf`). Nessun cambio a prompt, soglie, quote o regola di
scelta delle coppie. Le 12 coppie si scelgono con la regola fissa il giorno del
collaudo, quindi la decisione BoJ del 18/12 entra se è tra le più recenti.
Nessuna chiamata LLM è stata fatta su questo documento prima di questa decisione.

## 2. Collaudo il 29/12/2026, oltre il tetto di dicembre (29/12/2026)

**Caso.** Il criterio 6 chiede che il collaudo stia nel tetto unico di 10 $/mese
condiviso con l'AI in ombra. A dicembre erano già spesi 6,69 $ e il collaudo costa circa
4,2–4,5 $. Il 9/12 Giacomo aveva chiesto niente chiamate H-B a dicembre e il collaudo il
2 gennaio.

**Decisione di Giacomo, 29/12/2026 11:12–11:13 UTC:** "ma possiamo accettare per una
volta uno sforamento del budget? Tanto non è che sposti molto" e "tanto tutto quello che
succederà dopo dipenderà dall'esito di questo test". Il collaudo si fa il 29/12 con il
tetto alzato una volta a 11,6 $ per dicembre (anche per l'AI v2 fino al 31/12, per non
saltare i suoi giri). Dal 1/1/2027 il tetto torna 10 $.

**Effetto.** La parte del criterio 6 "dentro il tetto unico di 10 $/mese" è derogata per
dicembre 2026 su decisione di Giacomo. Le altre parti restano: costo dei test di
ripetibilità sotto 5 $ (controllato da `hb report`/`hb activate`) e costo atteso a regime
sotto 1 $/mese. Coppie: `hb-collaudo/news-2026-12-29` (scelte prima di qualunque chiamata).

## 3. Previsione BoJ scritta "<1.50%" (29/12/2026)

**Caso.** Per la BoJ del 18/12/2026 il calendario Forex Factory riporta la previsione come
"<1.50%" (e il precedente "<1.25%"). Il lettore della previsione (`benchmarks._pct`)
accettava solo numeri con "%", quindi la previsione risultava mancante.

**Decisione di Giacomo, 29/12/2026 11:30 UTC** ("procedi con i punti 1 e 2", sulla
proposta di leggere "<1.50%" come 1,50): il simbolo "<" davanti al numero si ignora e la
previsione vale il numero scritto.

**Effetto.** Solo il lettore della previsione; nessun cambio a prompt, soglie o regole.

## 4. Istantanea del calendario prima delle decisioni BoJ (29/12/2026): non serve

Proposta il 29/12 e approvata da Giacomo, poi **non applicata** perché basata su una
lettura sbagliata. Il calendario viene già letto ogni 30 minuti (attività "FxAgentNext
news"), e l'archivio scrive un record nuovo solo quando il contenuto cambia. La notte del
17-18/12 ogni lettura, fino alle 03:01 UTC, ha dato "unchanged" (`data/news/archive.log`),
quindi l'ultimo record, del 17/12 15:01 UTC, è quello valido prima della decisione delle
02:53. Il codice (`rate_expectation`) richiede che sia lo stesso giorno UTC la data
dell'evento in calendario, non quella del record. Con la decisione 3 la previsione BoJ
del 18/12 risulta 1,50, uguale al tasso deciso (1,5).

## Criterio 7: esito (29/12/2026)

Prime decisioni con previsione archiviata, su `hb-collaudo/news-2026-12-29`:

| Banca | Pubblicata (UTC) | Previsione | Deciso |
|---|---|---|---|
| Fed | 9/12 19:00 | 4,25 | 4,25 |
| BCE | 17/12 13:15 | 2,90 | 2,90 |
| BoE | 17/12 12:00 | 4,25 | 4,00 |
| BoJ | 18/12 02:53 | 1,50 | 1,50 |

Titoli del calendario agganciati per tutte e quattro: criterio 7 superato.

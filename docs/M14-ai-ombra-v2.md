# M14 — AI in ombra v2 (contesto verificato)

Stato: codice pronto nel branch `claude/project-thread-8y8jmv`, **non attivato e non installato sul PC**.
Modello (`claude-opus-5-5`), prompt congelato (`PROMPT_SHA 6d3fa1ed…`) e criteri M7 **invariati**.
La serie `ai-ombra-v1` resta com'è: i suoi file (`data/ai/runs/`, `data/news/cb-text/`) non vengono più scritti dal codice v2.

## Cause corrette (dalla review dell'8/12)

| # | Difetto v1 | Correzione v2 |
|---|---|---|
| 1 | `collect_sources` prendeva gli ultimi 2 testi per *ricezione*: al primo giro il feed li dava dal più nuovo al più vecchio, quindi venivano scelti i **più vecchi** pubblicati | scelta per `published_at`; disponibilità = `received_at <= as_of` **e** `published_at <= as_of` (`context_v2.available_documents`) |
| 2 | finestra di 60 giorni applicata a `received_at` | età calcolata da `published_at`; controllo di freschezza esplicito (ultima decisione ≤ 63 giorni e nessuna decisione in calendario mancante in archivio) |
| 3 | PDF BoJ salvati come byte grezzi (`%PDF-…`) | estrazione testo con `pypdf` (dipendenza base: l'archivio news gira con la venv della dashboard) |
| 4 | minute Fed = comunicato stampa che le annuncia | si segue il link `fomcminutesYYYYMMDD.htm` e si archivia il verbale integrale |
| 5 | nessun testo BCE (il feed tiene 15 voci; i resoconti si chiamano "Meeting of …") | indici annuali BCE (`govcdec/mopo/<anno>/html/index_include.en.html`, `monetary-policy-statement/<anno>/…`) ogni 2 ore; classificazione anche per percorso URL |
| 6 | stesso documento due volte (http/https della BoJ), nessuna versione | URL canonico (https, host minuscolo, senza frammento); nuova lettura con testo diverso = `version` +1, mai riscrittura; byte grezzi in `cb-raw/<sha[:2]>/<sha>.{pdf,html}` |
| 7 | eventi retroattivi (8 run del 18/11 su decisioni di settimane prima) | evento solo se `published_at >= started_at` della serie v2 e nelle ultime 36 ore; deduplica per URL del documento |
| 8 | qualità = solo lunghezza | `cbdocs.text_problems`: byte PDF residui, caratteri non stampabili, caratteri di sostituzione (codifica), quota di parole riconoscibili, **parole chiave del tipo di documento** (es. "federal funds rate", "deposit facility", "Bank Rate", "policy interest rate"); la lunghezza è solo una soglia minima contro le pagine vuote |
| 9 | nessuna copia di ciò che il modello ha letto | snapshot `data/ai/ai-ombra-v2/context/<anno>/<giorno>/<run_id>.json` con messaggio esatto, fonti, testi, documenti scelti e controlli |
| 10 | venerdì senza run | il codice ammette il venerdì; la causa è sul PC (pianificazione o avvio): vedi "Limiti residui" |

## Che cosa legge il modello

**Giudizio giornaliero (4 valute)**
- Calendario Forex Factory: obbligatorio, ricevuto da ≤ 36 ore e con eventi nella finestra del giudizio. Se manca il run è `skipped_context` (nessuna chiamata, costo 0).
- COT: se c'è; se più vecchio di 11 giorni è un avviso, non blocca.
- Per ogni banca: l'ultima decisione leggibile, più al massimo un documento successivo per tipo (conferenza stampa, verbale, rapporto previsioni) pubblicato dal giorno della decisione in poi.
- Una valuta il cui contesto non passa i controlli **non viene chiesta al modello** (il prompt congelato chiede un giudizio per ogni valuta elencata: così nessun giudizio è forzato). Il motivo resta nel record (`context_checks.failed`) e la valuta è fuori dalla valutazione M7 per quel giorno.

**Giudizio dopo una decisione (1 valuta)**
- La decisione appena pubblicata (deve essere leggibile, altrimenti `skipped_context`), il calendario (attese), la decisione precedente della stessa banca, l'ultimo verbale/conferenza/rapporto della stessa banca. Niente COT.

Testi lunghi: decisione 8.000 caratteri, altri 6.000, decisione dell'evento 12.000. Per verbali Fed, resoconti BCE e Summary of Opinions BoJ l'estratto parte dalla sezione di politica monetaria (ancore fisse nel codice) e l'etichetta dice "estratto".

## Controlli di completezza col calendario

Titoli Forex Factory usati: USD "Federal Funds Rate"/"FOMC Statement"/"FOMC Meeting Minutes"; EUR "Main Refinancing Rate"/"Monetary Policy Statement"/"Monetary Policy Meeting Accounts"; GBP "Official Bank Rate"; JPY "BOJ Policy Rate"/"Monetary Policy Statement". Una pubblicazione in calendario da più di 3 ore e assente in archivio rende incompleto il contesto di quella valuta.

## Serie e record

- `data/ai/ai-ombra-v2/series.json`: scritto una sola volta da `fxnext ai activate-v2`; prima nulla parte.
- `data/ai/ai-ombra-v2/runs/…jsonl`: come v1 più `series`, `context_version = ctx-v2`, `currencies_asked`, `context_checks`, `context_file`, tempi `as_of`, `context_built_at`, `request_sent_at`, `response_at`, `written_at`; per gli eventi `trigger_doc_url`, `trigger_published_at`, `trigger_received_at`.
- Stati: `ok`, `failed`, `skipped` (tetto), `skipped_context`.
- Tetto di spesa unico: somma v1 + v2 nel mese.
- Giudizi precedenti mostrati al modello: solo quelli della serie v2.
- Cruscotto: mostra v2 quando `series.json` esiste, con la serie indicata e le valute chieste.

## Procedura di attivazione (da eseguire solo con approvazione esplicita)

1. Unire il branch (PR) e aggiornare `~/FxAgentNext-ui` e la venv AI `C:\Users\HP\fxnext-ai` (serve `pypdf`, ora dipendenza base).
2. Backfill una tantum dell'archivio v2: `fxnext news-archive --source centralbanks --cb-refetch-known --out C:\Users\HP\FxAgentNext\data\news`.
3. Controllo: `fxnext ai preview --series v2 --news … --out … --json anteprima.json` deve mostrare 4 valute chieste, nessun blocco, e per ogni banca date di pubblicazione e testi leggibili.
4. `fxnext ai activate-v2 --out C:\Users\HP\FxAgentNext\data\ai` (data di inizio della serie).
5. In `ai-mattino.cmd` e `ai-eventi.cmd` aggiungere `--series v2` ai comandi `ai daily` e `ai events`. Da quel momento la v1 non gira più (archiviata).
6. Primo giorno: `fxnext ai status --series v2` e lettura dello snapshot del contesto.

Annullamento: togliere `--series v2` dai due .cmd (la v1 riprende identica); i file v2 restano come archivio.

## Limiti residui

- Ora di pubblicazione BCE scoperta dagli indici: solo il giorno (`published_precision = day`); il feed, quando la riporta, dà l'ora esatta.
- Le ancore delle sezioni dipendono dai titoli usati dalle banche; se cambiano, l'estratto torna all'inizio del testo (segnalato come "estratto").
- Le parole chiave per tipo di documento sono una verifica minima di contenuto, non di completezza semantica.
- I controlli col calendario valgono solo per gli eventi che Forex Factory elenca e da quando l'archivio calendario esiste (18/11/2026).
- Venerdì: la pianificazione `FxNext AI mattino` risulta lun–ven; la causa dei venerdì mancanti è da cercare nello storico dell'Utilità di pianificazione (verifica in corso).

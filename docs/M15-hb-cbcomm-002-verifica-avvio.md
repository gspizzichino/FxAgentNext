# hb-cbcomm-002: verifica dei criteri di avvio (29/12/2026)

Verifica richiesta da Giacomo il 29/12/2026 12:40 (ora italiana) come condizione per l'attivazione
in sola raccolta e misura. La pre-registrazione congelata non è stata modificata.

## Identificativi

| Cosa | Valore |
|---|---|
| Pre-registrazione | `docs/M15-prereg-hb-cbcomm-002.md`, sha256 `8de8d83951b06a7cf8c6832f5c67c50e06dde5f37edc70d23179a977ab872c73` (uguale al file `.sha256` del congelamento) |
| Commit del congelamento | `0dc67af` (09/12/2026) |
| Prompt | sha256 `12a7b23b07cb612e747ad610bed9e62a6a46ad03e6137e427f84b2e8f5b0e63e` (appendice del testo congelato, controllato da `test_002_prompt_is_the_document_appendix`) |
| Modello | `claude-opus-5-5`, come da testo congelato |
| Correzioni dopo il congelamento (codice, non protocollo) | `40bdead` comunicato BoJ con cambio di tasso letto come decisione e recupero dai feed archiviati; `17534cb` previsione BoJ scritta "<1.50%" letta come 1,50. Motivazioni in `docs/M15-hb-cbcomm-002-decisioni.md` |
| Report del collaudo | `docs/M15-hb-cbcomm-002-collaudo/report-ripetibilita-2026-12-29.json` (fixture e ripetibilità insieme), log `repeat-002-2026-12-29.log`, coppie `pairs-2026-12-29.txt` |

## Criteri della sezione 10

| # | Criterio | Esito | Evidenza |
|---|---|---|---|
| 1 | Test automatici verdi | superato | `tests/test_t24_hb.py`, 32 test, tutti verdi sul commit di questa PR; suite completa verde, ruff pulito, import-linter 14 contratti rispettati. Il bootstrap non ha un test isolato: è verificato dentro `evaluate` su dati sintetici con effetto noto (`test_outcomes_are_mutually_exclusive_and_strong_effect_passes`) |
| 2 | Fixture sintetiche 9 su 9 | superato | `fixtures_ok: 9/9`; F7 ha un run di una versione precedente del testo, elencato in `fixtures_superseded` e non contato |
| 3 | Ripetibilità sulle 12 coppie | superato | 11 coppie su 12 con esito uguale in almeno 2 run su 3 (soglia 10); scarto massimo 1; schema 36/36 |
| 4 | Citazioni | superato | 628 restituite, 628 controllate (copertura 100%); forward guidance 143/143; secondarie 485/485; 0 componenti invalidate, 0 valide con citazioni mancanti |
| 5 | AI in ombra v2 stabile | superato | 15 giorni feriali consecutivi (09/12–29/12) con run giornaliero `ok`, nessun `skipped_context`; 18 run su 18 `ok`. Nota: la decisione BoJ del 18/12 è sfuggita al feed (problema del feed, non del contesto), corretta in `40bdead` |
| 6 | Costi | superato | ripetibilità 4,2649 $ (soglia 5 $); fixture 0,3164 $; totale 002 4,5813 $. A regime circa 0,6 $/mese (stima: costo medio per coppia del collaudo per circa 48 eventi l'anno di Fed, BCE, BoE e BoJ); il tetto condiviso di 10 $/mese conta tutte le cartelle `hb-cbcomm-*` (`test_budget_is_shared_with_the_shadow_ai`). A dicembre il tetto è 11,6 $ per la deroga del 29/12 (decisione 2) |
| 7 | Titoli del calendario e previsione | superato | Fed 4,25 → 4,25; BCE 2,90 → 2,90; BoE 4,25 → 4,00 (sorpresa reale); BoJ 1,50 → 1,50 (decisione 4) |

## Le 12 coppie (forward guidance, 3 run ciascuna)

| Coppia | Valori | Esito uguale | Transizione numero↔null | Scarto | Costo medio per run |
|---|---|---|---|---|---|
| fed-decision 12-09 ~ 10-28 | −1, 0, null | **no** | sì | 1 | 0,044 $ |
| fed-decision 10-28 ~ 09-16 | −1, null, −1 | sì | sì | 0 | 0,041 $ |
| fed-minutes 11-18 ~ 10-07 | 0, 1, 1 | sì | no | 1 | 0,174 $ |
| fed-minutes 10-07 ~ 08-19 | 2, 2, 2 | sì | no | 0 | 0,152 $ |
| ecb-decision 12-17 ~ 10-29 | 0, 0, 0 | sì | no | 0 | 0,103 $ |
| ecb-decision 10-29 ~ 09-10 | 1, 1, 1 | sì | no | 0 | 0,131 $ |
| ecb-minutes 11-26 ~ 07-09 | 2, 2, 2 | sì | no | 0 | 0,233 $ |
| boe-decision 12-17 ~ 11-05 | 0, 1, 0 | sì | no | 1 | 0,125 $ |
| boe-decision 11-05 ~ 09-17 | 1, 1, 1 | sì | no | 0 | 0,142 $ |
| boj-decision 12-18 ~ 10-30 | 0, 0, 0 | sì | no | 0 | 0,100 $ |
| boj-decision 10-30 ~ 09-18 | 0, 0, 0 | sì | no | 0 | 0,104 $ |
| boj-minutes 12-28 ~ 11-10 | 0, 0, 0 | sì | no | 0 | 0,073 $ |

Accordo numerico 11/12, accordo sulle astensioni 0/12 (nessuna coppia con tre null). Componenti
secondarie: 185 valide, 31 astenute.

I 36 run falliti per chiave API assente nel primo tentativo (costo 0, nessuna chiamata al modello)
sono in `data/ai/hb-cbcomm-002-falliti-2026-12-29/` sul PC e non sono contati.

## Attivazione

Un'attivazione fatta il 29/12 alle 12:41, prima di questa PR, è stata sospesa pochi minuti dopo senza
alcun evento raccolto (file rinominato in `series.json.sospeso-2026-12-29`). L'attivazione valida è
quella fatta dopo la pubblicazione di questa verifica: la sua data è in
`data/ai/hb-cbcomm-002/series.json` e fa partire i 24 mesi.

Modalità: sola raccolta e misura, isolata da M7 e dall'execution, dentro il tetto mensile condiviso.
Lettura intermedia solo descrittiva; verdetto a 24 mesi dall'attivazione, indipendentemente dal
numero di eventi.

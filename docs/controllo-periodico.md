# Controllo periodico della raccolta (`fxnext ai check`)

Richiesto da Giacomo il 29/12/2026. Gira ogni giorno sul PC, **non fa chiamate al modello** e non
calcola alcuna valutazione predittiva di H-B: solo conteggi, tempi e hash. Scrive
`data/ai/controlli/<data>.json` e `data/ai/controlli/ultimo.md`; con `--telegram` manda su Telegram
solo le anomalie, se ce ne sono.

```
fxnext ai check --news data/news --out data/ai --repo C:\Users\HP\FxAgentNext --telegram
```

| Voce | Come si misura |
|---|---|
| Continuità della raccolta | giri dell'archivio notizie negli ultimi 7 giorni (`archive.log`), buchi oltre 1,5 ore, errori per fonte, ultimo dato salvato per fonte; calendario fermo oltre 48 ore, sentiment oltre 6 ore, COT oltre 10 giorni |
| Eventi H-B attesi e acquisiti | attesi: voci del calendario (tasso deciso, statement, verbali, Summary of Opinions di Fed, BCE, BoE, BoJ) passate da 12 ore e successive all'avvio; acquisiti: eventi costruiti da `cb-text-v2` con le regole di H-B |
| Documenti mancanti | eventi attesi dal calendario senza documento in archivio |
| Ritardi di acquisizione | ricezione meno pubblicazione per ogni evento H-B (anomalia oltre 6 ore); ritardo dell'inizio della misura |
| Run riusciti, falliti e saltati | esiti dei run di AI in ombra v2 e di H-B nella finestra, con i motivi |
| Astensioni e componenti invalidate | stato delle componenti dei run H-B riusciti, e della forward guidance a parte |
| Motivazioni delle esclusioni | esclusione dall'endpoint primario (`primary_exclusion`), eventi non applicabili, run saltati |
| Spesa effettiva | spesa del mese per serie (v1, v2, ogni `hb-cbcomm-*`) contro il tetto condiviso: 10 $, 11,6 $ solo a dicembre 2026 |
| Integrità degli archivi | righe JSON leggibili; hash dei record e dei testi di `cb-text-v2` ricalcolati; file grezzi `cb-raw` presenti e integri; prompt H-B uguale al congelato (`12a7b23b…`); pre-registrazione uguale alla congelata (`8de8d839…`); ogni run H-B con input presente e coerente e documenti ritrovati in archivio; file dei giorni chiusi mai modificati dopo il controllo precedente |

## Eventi non riprocessati

Il protocollo di H-B registra un solo tentativo per evento: un evento fallito per un errore temporaneo
o saltato per il tetto di spesa non viene ripreso dalla raccolta. Il controllo lo segnala ogni giorno
come anomalia ("non riprocessato"), senza ripeterlo: ogni decisione su questi eventi spetta a
Giacomo e non modifica il protocollo.

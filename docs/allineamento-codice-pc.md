# Codice in uso sul PC e repository GitHub (29/12/2026)

Verifica richiesta da Giacomo il 29/12/2026: il repository deve rappresentare fedelmente il codice
effettivamente usato. Confronto file per file (`diff -r` del pacchetto installato con `git archive`
del commit), esclusi i `__pycache__`.

| Uso | Dove gira | Codice | Su GitHub |
|---|---|---|---|
| Motore demo (spento dal 29/12) | `~/fxnext-demo` (installazione non modificabile) | identico al commit `1b960b5` | sì, su `main` |
| Archivio notizie (calendario, COT, sentiment), dashboard | `~/FxAgentNext-ui`, ambiente `.venv` | checkout pulito di `main` `7b55947` | sì |
| AI in ombra v2, testi delle banche centrali, H-B | `~/fxnext-ai` (installazione non modificabile) | identico al branch `claude/project-thread-xhd2uf` (PR 24) | sì, in PR 24, da fondere in `main` |
| Sviluppo e collaudo H-B | `~/fxnext-m14`, branch `claude/project-thread-agwcrr` | fuso per intero nel branch della PR 24 | sì, tramite PR 24 |

Fuori dal repository restano solo gli script di avvio del PC, che contengono percorsi locali:
`~/fxnext-ai/ai-mattino.cmd`, `~/fxnext-ai/ai-eventi.cmd` (con la deroga del tetto di dicembre e la
riga `hb run`), `~/fxnext-avvio.sh` (motore disattivato) e `~/FxAgentNext-ui/scripts/news-archive.sh`
(questo è nel repository). Le attività pianificate sono tre: "FxAgentNext news", "FxNext AI eventi",
"FxNext AI mattino".

Dopo la fusione della PR 24, `~/fxnext-ai` andrà reinstallato da `main` per tornare a un unico
riferimento.

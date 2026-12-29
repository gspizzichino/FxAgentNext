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

## Raccolta informativa al 29/12/2026

Archivio `data/news`, un giro ogni 30 minuti (si salva un record solo quando il contenuto cambia):

- 1.363 giri a dicembre; un solo buco oltre 1,5 ore, il 16/12 dalle 16:31 alle 19:15 UTC. Il fermo
  del motore demo dal 21 al 29/12 non ha toccato la raccolta.
- Calendario, sentiment, feed BCE, BoE e BoJ e testi delle banche centrali: aggiornati oggi o ieri.
- Feed Fed: ultimo cambiamento il 09/12 (decisione FOMC); il prossimo atteso è il verbale del 30/12.
- COT: errori HTTP 503 della CFTC fino al 20/12, poi regolare; ultimo dato salvato il 23/12 (uscita
  settimanale, spostata dalle feste).
- Sentiment myfxbook: 51 errori di login, tutti vecchi (dal 21/11); oggi regolare.
- AI in ombra v2: 18 run su 18 `ok` dal 09/12; H-B attivo dalle 11:45 UTC del 29/12.

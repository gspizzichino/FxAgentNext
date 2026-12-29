# Debito tecnico noto

Registro aperto il 29/12/2026 per decisione di Giacomo ("Registra C1–C6 come debito tecnico noto.
C1 e C2 devono essere completati prima di qualsiasi futura riattivazione del trading automatico").
Origine: review del 08/12/2026 (`review/fxagentnext-consolidation-research-direction-2026-12-08.md`,
sezioni 3 e 4), con i test di accettazione proposti lì.

Stato al 29/12/2026: motore demo spento, nessuna posizione aperta, nessun ordine pendente; nessuno
dei sei interventi è stato fatto.

| # | Intervento | Problema | Vincolo | Stato |
|---|---|---|---|---|
| C1 | Fail-closed sulle fasi interne: se `reconcile`, `protect` o `limits` falliscono nel passo, `signals` non apre; `protect` gira anche se `reconcile` fallisce; eccezioni fuori dal blocco danno allarme e uscita con codice ≠ 0 | P1: un errore interno non ferma le entrate (`execution/engine.py`, `DemoEngine.step`) | **obbligatorio prima di riattivare il trading automatico** | aperto |
| C2 | Outbox delle chiusure (`close_intents`: REQUESTED → SENT → FILLED/PARTIAL/REJECTED/UNKNOWN; UNKNOWN risolto solo dai deal; ritentativo con attesa crescente; un avviso per posizione e ora) | P3: le uscite a tempo ritentano ogni 5 s senza limite né registro della richiesta | **obbligatorio prima di riattivare il trading automatico** | aperto |
| C3 | Telegram fuori dal ciclo del motore (thread con coda, rispetto di `retry_after`) | P4: rete verso Telegram e MT5 in linea nel ciclo, ritardo p99 28 s | prima di un nuovo periodo di trading, consigliato | aperto |
| C4 | Allarme del motore fermo (`fxnext demo watchdog` pianificato ogni 5 minuti; rete del PC assente da decidere) | P2: due fermi senza avviso nel demo (23/11, 7/12) e il fermo del 21–29/12 | prima di un nuovo periodo di trading, consigliato | aperto |
| C5 | Ritentativo delle barre misurato dall'avvio del processo, sempre entro `max_lateness_s` | P6: slot chiusi come BAR_NOT_AVAILABLE dopo un riavvio tardivo | bassa priorità | aperto |
| C6 | Registro di parità per trade (rischio pianificato ed effettivo, R teorico, simulato e osservato, componenti di costo) | P5: nessun confronto teorico/simulato/broker sullo stesso trade | serve per misurare una strategia nuova, non per la sicurezza | aperto; la riconciliazione al centesimo con MT5 è fatta (vedi `docs/M3-demo-report-finale.md`) |

## Come riattivare il motore (solo dopo C1 e C2)

Il motore non riparte da solo: in `~/fxnext-avvio.sh` il passo 2 parte solo con `FXNEXT_DEMO=1`
(modifica del 29/12/2026, copia dell'originale in `~/fxnext-avvio.sh.bak-20261229`). Nessuna
attività pianificata avvia il motore. Il kill switch nel database demo resta `on`.

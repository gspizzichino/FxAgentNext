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

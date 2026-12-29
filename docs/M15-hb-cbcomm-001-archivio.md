# hb-cbcomm-001 — Archivio: congelato, collaudato, mai avviato

Stato deciso da Giacomo l'8/12/2026: `hb-cbcomm-001` è archiviato come protocollo congelato, collaudato ma **mai avviato**. Non ha eventi ufficiali, non ha letture e non ha mai avuto `fxnext hb activate`. Lo sostituisce `hb-cbcomm-002` (`docs/M15-prereg-hb-cbcomm-002.md`), che ne risolve le ambiguità A1/A2. I risultati di 001 non contano mai per 002.

## Cosa resta conservato

| Elemento | Dove | Impronta |
|---|---|---|
| Documento congelato | `docs/M15-prereg-hb-cbcomm-001-congelato.md` (non modificato) | sha256 `6a36f0cfe8d7399a565e78a31f0a9de66d1fda10af8407d5a20589bb5c15d987` (il test lo verifica) |
| Codice collaudato | commit `a30c4fcf78abcd03eed979a2fdfaf57cad60350b` (contiene 326a671 e 810ab8f), presente nella storia del branch di 002 | prompt+schema `PROMPT_SHA` `9d1aa000f7d4fa7cde699a7b6143fc360dd995c097b69a689945c6c1722f5411` |
| Run del collaudo (6 fixture + 36 ripetibilità) | `data/ai/hb-cbcomm-001/runs/2026/2026-12-08.jsonl` e 42 file in `inputs/2026/` | sha256 del jsonl `833096fe039df2bed342ad42d535ed33e8244f49f9eecdf72abc44aaa61ac061` |
| Report e log | `docs/M15-hb-cbcomm-001-collaudo/` (copia anche in `data/ai/hb-cbcomm-001/collaudo/`) | `report.json` `53b719c8fe80a6083588862300f0820f1841ac5a5763e9910e095d3a19caff57`, `repeat.log` `556e39ed831f1523abf896256d74e7e16033a42e33728394e528457b2928bdbd` |
| Chiamate fallite (schema con 18 unioni, costo 0 $) | `data/ai/hb-cbcomm-001-falliti-2026-12-08/` (12 run, 2 tentativi) | — |

`data/` non è nel repository: le cartelle restano sul PC.

## Storia

1. 326a671: implementazione. L'API ha rifiutato lo schema (18 parametri con unioni, limite 16): 6 chiamate fallite, 0 $.
2. 810ab8f: `direction` facoltativo e mai null, come nell'appendice A del documento congelato (12 unioni). Il codice ora coincide con la specifica, che non cambia.
3. a30c4fc: i messaggi di spesa indicano il tetto condiviso v1+v2+H-B.
4. Collaudo dell'8/12/2026 su 810ab8f, codice installato nella venv `.venv-m14`, copia di lavoro delle news con 17 documenti 2026 di BoJ e BCE in più.

## Risultati del collaudo

- Fixture: 6/6 (F1 0, F2 +2, F3 +2, F4 −2, F5 −1, F6 astensione).
- Ripetibilità: 12 coppie, `passed` secondo il codice di 001 (12/12 in accordo, scarto massimo 1). Le astensioni contavano come esito, quindi due coppie con transizioni numero↔null risultavano in accordo: fed-decision 09-16 (null, null, 0) e boj-decision 09-18 (1, null, null). È l'ambiguità A1/B1.
- Schema valido: 36/36.
- Citazioni: 536/539 riscontrate. Il criterio letterale di 001 ("citazioni verificate al 100%") **non è superato**. Le 3 non riscontrate sono tutte in `tone_change` (1 in boe-decision 09-17, 2 in boj-minutes 11-10), componenti invalidate.
- Componenti: 177 valide, 36 astensioni, 3 invalide.
- Costo: 4,2256 $ (fixture 0,1820 $, ripetibilità 4,0435 $), dentro il limite di 5 $. Le 12 chiamate fallite sono costate 0 $.

## Ambiguità che hanno portato a 002

- A1: forward guidance, 0 descritto sia come "invariata" sia come "nessuna guidance in entrambi", mentre "null se nessun testo contiene guidance". Rimozione della guidance e documento incompleto non erano distinti.
- A2: dissenso, 0 significava sia "unanime" sia "nessuna informazione".
- B1: la ripetibilità contava le astensioni come accordo senza riportarle.
- Citazioni: criterio al 100% non raggiunto e non definito per copertura e componenti secondarie.
- Orari: nessuna regola per gli eventi con sola data (le decisioni BCE nell'archivio hanno solo la data).
- Benchmark: il calendario archiviato non ha mai il campo `actual`, quindi la sorpresa sul tasso non sarebbe mai stata calcolata.

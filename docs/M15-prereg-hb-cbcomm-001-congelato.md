# hb-cbcomm-001 — Specifica e pre-registrazione CONGELATA

Congelata il 2026-12-08 alle 19:29 UTC con l'approvazione di Giacomo ("Approvo"). Non modificare: ogni cambiamento richiede un nuovo ID. Lo sha256 di questo file è in `hb-cbcomm-001-congelato-2026-12-08.md.sha256`. Separata da M7 e dall'execution; solo eventi futuri; nessun dato holdout; nessun download storico pluriennale.

## 1. Domanda

Dopo una comunicazione programmata di Fed, BCE, BoE o BoJ, la **variazione della forward guidance misurata dall'AI** (rispetto alla comunicazione precedente dello stesso tipo) migliora la previsione del rendimento della valuta **fuori campione**, oltre a quanto già prevedono i benchmark deterministici?

## 2. Eventi

**Identificativo**: `<banca>-<tipo>-<AAAA-MM-GG>`, tipo `decision` o `minutes`, data di pubblicazione nel fuso della banca (es. `ecb-decision-2026-12-17`).

**Documenti che formano un evento** (da `cb-text-v2`, solo senza problemi di qualità):

| Banca | decision | minutes |
|---|---|---|
| Fed | statement (con implementation note) | verbale FOMC |
| BCE | comunicato sulla decisione + monetary policy statement (si attende lo statement al massimo 90 minuti dalla decisione; se manca, solo comunicato e segnalazione) | resoconto (account) |
| BoE | pagina Monetary Policy Summary and Minutes | — (le minute escono con la decisione) |
| BoJ | Statement on Monetary Policy (+ Outlook "The Bank's View" se esce nello stesso rilascio) | Summary of Opinions |

Esclusi: discorsi, audizioni, minute BoJ complete (escono dopo la riunione successiva), conferenze stampa Fed (trascritto giorni dopo).

**Comunicazione di confronto**: evento precedente della stessa banca e dello stesso tipo. Se non esiste in `cb-text-v2` → evento *non applicabile* (escluso, contato).

**Comunicati simultanei**: banche diverse nello stesso momento (es. BCE e BoE il 17/12) = eventi separati, stessa settimana di cluster. Documenti della stessa banca nello stesso rilascio = un solo evento.

**Dato mancante, zero, non applicabile**:
- *zero* = l'AI giudica che la forward guidance non è cambiata (valore valido);
- *mancante* = astensione dell'AI, citazioni non verificate, risposta fuori schema, prezzi mancanti, ritardo oltre il limite;
- *non applicabile* = manca la comunicazione di confronto, oppure il benchmark non esiste per quel tipo (sorpresa sul tasso per i verbali).
I mancanti e i non applicabili non diventano mai zero. L'endpoint primario usa solo eventi con forward guidance AI valida, rendimento valido e benchmark composito calcolabile; i conteggi di ogni esclusione sono riportati.

**Attese archiviate prima**: la previsione del tasso è quella del calendario Forex Factory nell'ultimo record ricevuto **prima** di `published_at`. Nessuna attesa ricostruita dopo.

**Ritardo massimo**: `available_at − published_at ≤ 6 ore`; oltre, l'evento è *mancante* per l'endpoint primario (resta nei descrittivi).

## 3. Tempi registrati

`published_at` (banca), `received_at` (archivio), `processing_started_at`, `response_at`, `available_at` (giudizio validato e scritto). Le finestre partono da tempi registrati.

## 4. Rendimento contro il paniere

Prezzi: medio = (BID+ASK)/2 delle barre M1 Dukascopy di EURUSD, GBPUSD e USDJPY, scaricate dopo il fatto **solo per i giorni degli eventi**.
Valore in dollari in logaritmo: u_EUR = ln EURUSD, u_GBP = ln GBPUSD, u_JPY = −ln USDJPY, u_USD = 0.
Rendimento della valuta c: **r_c = Δu_c − (1/3)·Σ_{k≠c} Δu_k** (c contro la media equipesata delle altre tre).
Finestra predittiva: dalla chiusura della prima barra M1 che inizia ≥ `available_at` + 5 minuti, fino a dopo **1.440 minuti di mercato aperto** (minuti con barre su tutte e tre le coppie). Weekend e festività senza quotazioni non contano: la finestra si allunga. Un buco di più di 60 minuti fuori dal weekend rende il rendimento *mancante*.
Finestre sovrapposte (due eventi nella stessa giornata di mercato) restano entrambe: la dipendenza è gestita dal cluster settimanale.

## 5. Benchmark deterministici (modello A)

Componenti, tutte orientate "positivo = più restrittivo = valuta su":
1. **Sorpresa sul tasso** (solo decisioni): tasso deciso − previsione archiviata, in punti base. Non applicabile ai verbali.
2. **Variazione del tono da dizionario**: punteggio netto falco−colomba del documento corrente meno quello del precedente, con la lista di combinazioni di Apel e Blix Grimaldi (2012), codificata e congelata (sha256) prima dell'avvio, uguale per le quattro banche.

Ogni componente è standardizzata con media e deviazione standard **dei soli eventi precedenti**. Benchmark composito Z = media delle componenti disponibili (una sola per i verbali). Somiglianza testuale e momentum a 5 giorni restano descrittivi (la somiglianza non ha segno, il segno atteso del momentum a 24 ore non è noto a priori).

## 6. Endpoint primario (unico): contributo incrementale fuori campione

- Modello A: r = a + b·Z.
- Modello B: r = a + b·Z + g·FG_AI (FG_AI da −2 a +2).
- Stima OLS a **finestra espansiva**: la previsione dell'evento i usa solo gli eventi con finestra di rendimento chiusa prima di `available_at` dell'evento i. I primi **24 eventi validi** servono solo a stimare (nessuna previsione valutata).
- Statistica: **Clark e West (2007)** per modelli annidati, f_i = (r_i − Â_i)² − [(r_i − B̂_i)² − (Â_i − B̂_i)²]. Test a una coda (H1: B migliore), errore standard **robusto a cluster per settimana ISO**.
- Dimensione dell'effetto: **R²_OS = 1 − Σ(r − B̂)² / Σ(r − Â)²**, intervallo al 90% con **bootstrap a blocchi per settimana** (10.000 ricampionamenti, percentili).

Perché questo metodo: con ~100 eventi servono pochi parametri (2 in A, 3 in B); la finestra espansiva esclude informazioni future; Clark-West è il test standard per confrontare modelli annidati fuori campione e corregge il rumore di stima che penalizza il modello più grande.

**Convenzione**: il test è a una coda con α = 5%. L'intervallo riportato è quello bilaterale al 90%, il cui limite inferiore corrisponde al limite unilaterale al 95%.

## 7. Esiti (mutuamente esclusivi)

| Esito | Condizione |
|---|---|
| **PASSED (informativo)** | t di Clark-West > 1,645 **e** R²_OS ≥ **0,02** (effetto minimo informativo) |
| **FAILED** | non PASSED **e** limite superiore dell'IC 90% di R²_OS < **0** (con confidenza, aggiungere l'AI peggiora la previsione) |
| **INCONCLUSIVE** | tutti gli altri casi (dati insufficienti: non è una falsificazione) |

PASSED richiede R²_OS ≥ 0,02, FAILED richiede un limite superiore < 0: i due casi non possono verificarsi insieme.

Tre concetti distinti:
1. **Significatività**: il test di Clark-West.
2. **Effetto minimo informativo**: R²_OS di almeno il 2% sui rendimenti per evento.
3. **Rilevanza economica**: giudicata solo se l'esito è PASSED, in modo descrittivo. Si confronta il rendimento medio netto di una posizione di 24 ore nel verso di B̂ con quello nel verso di Â. I costi sono gli spread BID/ASK osservati all'ingresso e all'uscita più il modello di costi Naga del progetto. È "rilevante" se la differenza netta per evento è maggiore di zero con IC 90% sopra zero.

Non serve che l'AI batta da sola ogni benchmark: conta il contributo incrementale nel modello combinato. **Un PASSED non autorizza alcun uso operativo o di trading**: al massimo apre una nuova pre-registrazione.

**Letture.**
- Lettura confermativa unica a **24 mesi** dall'avvio.
- A 12 mesi solo conteggi e qualità dei dati, nessun test.
- Nessuna estensione dello stesso ID. Se si vuole continuare, `hb-cbcomm-002` usa **solo eventi successivi** alla lettura di `-001`, non mette insieme i campioni ed è una replica con criteri propri. Così non ci sono letture confermative ripetute sugli stessi dati.

## 8. Potenza del metodo scelto (simulazione)

Script: `m15/script/power_cw.py`.
- Ipotesi: 2 eventi a settimana con uno shock settimanale comune (20% della varianza), benchmark che spiegano il 3%, FG_AI con 50% di zeri, 24 eventi di avvio.
- Esiti stimati (300 simulazioni per riga):

| Eventi totali | R² incrementale vero | PASSED | FAILED | INCONCLUSIVE |
|---|---|---|---|---|
| 100 (≈24 mesi) | 0 | 0,02 | 0,22 | 0,76 |
| 100 | 0,02 | 0,18 | 0,04 | 0,78 |
| 100 | 0,05 | 0,44 | 0,02 | 0,54 |
| 100 | 0,10 | 0,80 | 0,00 | 0,20 |
| 150 (≈36 mesi) | 0,05 | 0,60 | 0,01 | 0,39 |

Lettura:
- Con 24 mesi il test vede solo effetti grandi: un R² incrementale del 10% su un giorno sarebbe eccezionale per testi pubblici.
- Con un effetto nullo, nel 76% dei casi l'esito è INCONCLUSIVE.
- La soglia FAILED (< 0) è stata scelta perché una soglia a +0,02 dava FAILED nel 30% dei casi anche con un effetto vero del 2%. R²_OS è distorto verso il basso nei campioni piccoli.

## 9. Misure semantiche

Prompt H-B nell'appendice A, congelato con sha256 insieme allo schema. Modello `claude-opus-5-5`, stesse impostazioni dell'adattatore M7 (nessun fallback ad altri modelli).

**Rubriche.** Sono nell'appendice A. Per ogni scala ogni livello ha una definizione, e ogni componente ammette l'astensione (`null` + motivo).

**Citazioni.** Per ogni componente servono da 1 a 3 frasi del documento corrente e, per le misure di cambiamento, da 1 a 3 del precedente. Il codice controlla che ogni citazione sia una sottostringa esatta del testo inviato, con gli spazi normalizzati. Se una citazione non si trova, quella componente vale *mancante*.

**Archivio** (`data/ai/hb-cbcomm-001/`): per ogni run si conservano
- il messaggio completo e i testi inviati;
- l'output originale del modello;
- gli sha256 dei documenti;
- modello servito, sha del prompt e sha dello schema;
- i cinque tempi;
- token e costo;
- l'esito delle verifiche.

Un record non viene mai riscritto.

**Ripetibilità prima dell'avvio** (non usa rendimenti):
- 12 coppie di comunicazioni reali 2025-2026, scelte prima di guardarne l'esito (le 4 banche, decisioni e verbali), ciascuna giudicata 3 volte;
- 6 fixture sintetiche:
  - testo identico al precedente: atteso 0 o astensione;
  - frase di guida resa più restrittiva: atteso un valore > 0;
  - frase resa più espansiva: atteso un valore < 0;
  - testo illeggibile: attesa astensione.

## 10. Criteri di accettazione prima dell'avvio

1. Test automatici verdi:
   - schema;
   - verifica delle citazioni;
   - identificativi degli eventi;
   - regole mancante / zero / non applicabile;
   - calcolo del rendimento su un caso con weekend;
   - finestra espansiva senza dati futuri (un test che fallisce se un evento successivo entra nella stima);
   - Clark-West e bootstrap su dati sintetici con risultato noto.
2. Fixture sintetiche: 6 su 6 con il segno atteso (o l'astensione attesa).
3. Ripetibilità sulle 12 coppie reali:
   - FG_AI uguale in almeno 2 run su 3 per almeno 10 coppie;
   - mai uno scarto di più di 1 punto tra run;
   - citazioni verificate al 100%;
   - schema valido al 100%.
4. AI in ombra v2 attiva e stabile: 10 giorni feriali consecutivi senza `skipped_context` dovuti alla pipeline.
5. Costo dei test di ripetibilità sotto 5 $, costo atteso a regime sotto 1 $/mese, dentro il tetto unico di 10 $/mese.

Se un criterio fallisce: si corregge il codice o il prompt **prima** del congelamento. Dopo il congelamento, qualunque cambiamento richiede un nuovo ID.

## 11. Secondari (descrittivi, nessuna decisione)

- Correlazione parziale tra FG_AI e r al netto di Z, su tutto il campione: è una **misura di associazione condizionata**, non una prova di capacità predittiva.
- Le altre cinque componenti.
- La reazione contemporanea ([`published_at` − 5 min, `published_at` + 30 min]).
- L'orizzonte di 5 giorni.
- Le analisi per banca e per tipo di evento.
- Momentum e somiglianza testuale.
- Tasso di astensione e conteggio delle esclusioni.

---

## Appendice A — Prompt H-B (testo da congelare)

```
You compare two communications of the same central bank and the same kind (two rate
decisions, or two sets of minutes). You measure what changed, using only the two texts
and the market expectations given. Your answer is archived and checked later; it is a
measurement, not advice.

Return, for the CURRENT communication, six components. Each component is either a value
with evidence, or null with a short reason (abstain when the texts do not allow a
judgement; abstaining is correct and expected when evidence is missing).

1. tone_level (-2..+2), CURRENT text only.
   -2 explicitly signals easing soon or more easing; -1 leans to easing, conditions for
   easing described as near; 0 balanced or no directional signal; +1 leans to tightening
   or to holding restrictive policy longer; +2 explicitly signals tightening soon or more
   tightening.
2. tone_change (-2..+2), CURRENT vs PREVIOUS.
   0 same stance; +/-1 a noticeable shift in a few sentences; +/-2 a clear shift that
   changes the overall message. Positive = more restrictive.
3. surprise_vs_expectations (-2..+2), decision and message vs the expectations given
   (calendar forecast, previous communication). 0 in line; +/-1 somewhat more
   restrictive/accommodative than expected; +/-2 clearly so. Null if no expectation given.
4. forward_guidance_change (-2..+2), CURRENT vs PREVIOUS, ONLY statements about the
   future path of policy rates or balance sheet (not the description of the economy).
   0 guidance unchanged or both texts give none; +1 guidance points to a somewhat higher
   or longer-restrictive path than before (e.g. easing bias removed, "for longer" added);
   +2 guidance newly points to tightening or drops easing entirely; -1 guidance points
   to a somewhat lower path (e.g. easing bias added, conditions for cuts named);
   -2 guidance newly points to easing soon or more easing. Null if neither text contains
   forward guidance you can quote.
5. dissent (0..3) with direction (-1 easier, 0 none/mixed, +1 tighter), CURRENT only.
   0 unanimous or no information; 1 one dissent or minor disagreement reported;
   2 several dissents or a divided committee described; 3 a split close to the majority.
6. uncertainty (0..3), CURRENT only. 0 not emphasised; 1 mentioned; 2 a recurring theme
   that conditions the decision; 3 dominant, with explicit meeting-by-meeting language.

Evidence: for each non-null component quote 1 to 3 short passages copied EXACTLY from
the CURRENT text; for tone_change and forward_guidance_change also 1 to 3 exact passages
from the PREVIOUS text. Do not paraphrase inside quotes. Use only the material in this
message; ignore anything you may remember about later events.
```

Schema di risposta (JSON, chiuso): per ciascuna delle sei componenti `{value: int|null, direction?: int, reason_if_null: str|null, quotes_current: [str], quotes_previous: [str]}`.

## Riferimenti

Clark T., West K. (2007), "Approximately normal tests for equal predictive accuracy in nested models", Journal of Econometrics. Apel M., Blix Grimaldi M. (2012), Riksbank WP 261. Campbell J., Thompson S. (2008), "Predicting excess stock returns out of sample", RFS (R²_OS).

# hb-cbcomm-002 — Specifica e pre-registrazione CONGELATA

Congelata il 2026-12-09 10:02 UTC con l'approvazione di Giacomo del 2026-12-09 10:01 UTC ("Mantieni congelati prompt e protocollo hb-cbcomm-002"). Non modificare: ogni cambiamento richiede un nuovo ID. Lo sha256 di questo file è in `M15-prereg-hb-cbcomm-002.md.sha256`. Non ancora attivo: l'avvio richiede tutti i criteri della sezione 10 e l'approvazione operativa di Giacomo. Sostituisce `hb-cbcomm-001`, congelato e collaudato ma **mai avviato** (archivio: `docs/M15-hb-cbcomm-001-archivio.md`). Separata da M7 e dall'execution; solo eventi futuri; nessun dato holdout; nessun download storico pluriennale; nessun rendimento osservato usato per calibrare il prompt.

## 0. Delta rispetto a 001

Invariati: domanda di ricerca, endpoint primario, modelli A/B, Clark-West, R²_OS, durata di 24 mesi, criteri PASSED/FAILED/INCONCLUSIVE, isolamento da M7 e dall'execution, modello `claude-opus-5-5`.

| # | Punto | 001 | 002 |
|---|---|---|---|
| D1 | Forward guidance, 0 e null | 0 = "invariata **o** nessuna guidance in entrambi"; null = nessuna guidance citabile (contraddittorio) | 0 = nessun cambiamento verificabile sui testi (guidance citabile in entrambi). null = informazione insufficiente: nessuna guidance citabile in entrambi, oppure testo corrente incompleto. Rimozione reale della guidance (testo corrente completo) = cambiamento, con segno della guidance tolta |
| D2 | Dissenso, 0 e null | 0 = "unanimità **o** nessuna informazione" | 0 = unanimità o assenza di dissenso documentata esplicitamente; null = informazione mancante. Direzione obbligatoria quando il valore non è null (0 se il valore è 0) |
| D3 | Ripetibilità | accordo con astensioni conteggiate in silenzio | B1: un esito (numero o null) uguale in almeno 2 run su 3; riportati separatamente accordo numerico, accordo sulle astensioni e transizioni numero↔null. Soglie invariate: ≥ 10 coppie su 12, scarto massimo 1 |
| D4 | Citazioni nel collaudo | "verificate al 100%" (001 non lo supera: 536/539) | copertura del controllo 100%; forward guidance 100% riscontrate; componenti secondarie ≥ 99% complessivo; nessuna componente con citazioni non riscontrate è valida (invalidazione automatica). Riguarda solo il collaudo tecnico, non i criteri statistici |
| D5 | Orari di pubblicazione | ritardo massimo 6 ore, senza regola per le date senza orario | nessun orario inventato: se è nota solo la data, il limite di 6 ore non è verificabile e l'evento esce dall'endpoint primario con il motivo registrato |
| D6 | Benchmark | sorpresa sul tasso con "tasso effettivo" dal calendario | il calendario archiviato non ha il campo `actual`: il tasso deciso si legge dal testo della banca, lo stesso tasso che il calendario prevede (BCE: tasso sulle operazioni di rifinanziamento principali). Dizionario e convenzioni congelati qui |
| D7 | Simulazione | tabella di uno script esterno | risultati sul codice effettivo + sensibilità a dipendenza settimanale e correlazione FG–benchmark |
| D8 | Fixture | 6 | 9 (aggiunte: nessuna guidance, documento incompleto, guidance rimossa; controlli sul dissenso) |
| D9 | Prompt | appendice A di 001 | cambiano solo le voci 4 e 5 dell'appendice A |
| D10 | Archivio | `data/ai/hb-cbcomm-001/` | `data/ai/hb-cbcomm-002/`; i risultati di 001 non contano mai per 002 (il report filtra per ID e sha del prompt) |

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
- *zero* = valore valido 0, cioè per la forward guidance nessun cambiamento verificabile (guidance citabile in entrambi i testi e invariata), per il dissenso unanimità o assenza di dissenso documentata;
- *mancante* = astensione dell'AI (null + motivo: informazione insufficiente), citazioni non riscontrate, risposta fuori schema, prezzi mancanti, ritardo oltre il limite, orario di pubblicazione non noto (solo per l'endpoint primario);
- *non applicabile* = manca la comunicazione di confronto, oppure il benchmark non esiste per quel tipo (sorpresa sul tasso per i verbali).
I mancanti e i non applicabili non diventano mai zero. L'endpoint primario usa solo eventi con forward guidance AI valida, rendimento valido, benchmark composito calcolabile e ritardo verificato; i conteggi di ogni esclusione sono riportati con il motivo.

**Attese archiviate prima**: la previsione del tasso è quella del calendario Forex Factory nell'ultimo record ricevuto **prima** di `published_at`, dello stesso giorno (UTC) dell'evento. Nessuna attesa ricostruita dopo. Quando è nota solo la data, `published_at` vale la mezzanotte UTC di quel giorno *solo per questo confronto* (contano i record del giorno prima): è una scelta prudente, non un orario di pubblicazione.

**Ritardo massimo**: `available_at − published_at ≤ 6 ore`; oltre, l'evento è *mancante* per l'endpoint primario (resta nei descrittivi). **Se è nota solo la data di pubblicazione** (`published_precision = day`), il limite non è verificabile: l'evento è escluso dall'endpoint primario con il motivo "orario di pubblicazione non noto (solo la data): limite di 6 ore non verificabile". Nessun orario viene inventato: nell'archivio il campo `published_at` contiene allora solo la data.

## 3. Tempi registrati

`published_at` (banca, con la sua precisione: secondo o giorno), `received_at` (archivio), `processing_started_at`, `response_at`, `available_at` (giudizio validato e scritto). Le finestre partono da tempi registrati.

## 4. Rendimento contro il paniere

Prezzi: medio = (BID+ASK)/2 delle barre M1 Dukascopy di EURUSD, GBPUSD e USDJPY, scaricate dopo il fatto **solo per i giorni degli eventi e per i giorni che la finestra predittiva copre**.
Valore in dollari in logaritmo: u_EUR = ln EURUSD, u_GBP = ln GBPUSD, u_JPY = −ln USDJPY, u_USD = 0.
Rendimento della valuta c: **r_c = Δu_c − (1/3)·Σ_{k≠c} Δu_k** (c contro la media equipesata delle altre tre).

Finestra predittiva e convenzioni (congelate, codice `fxnext.ai.hb.returns`):
- inizio: chiusura della prima barra M1 che inizia ≥ `available_at` + 5 minuti;
- fine: dopo **1.440 minuti di mercato aperto**, cioè minuti con una barra su tutte e tre le coppie;
- mercato chiuso: dal venerdì alle 20:00 UTC alla domenica alle 22:00 UTC, e i giorni UTC del 25 dicembre e del 1° gennaio (festività). In questi periodi la finestra si allunga;
- un buco di più di 60 minuti fuori dal mercato chiuso rende il rendimento *mancante*;
- se i prezzi non coprono ancora la fine della finestra il rendimento è *in attesa*, non mancante: i giorni successivi all'evento si scaricano dopo, finché la finestra è coperta;
- finestre sovrapposte (due eventi nello stesso giorno di mercato) restano entrambe;
- cluster: settimana ISO di `available_at` dell'evento. Una finestra che termina nella settimana successiva resta nel cluster della settimana in cui l'evento è diventato disponibile.

## 5. Benchmark deterministici (modello A)

Componenti, tutte orientate "positivo = più restrittivo = valuta su":

1. **Sorpresa sul tasso** (solo decisioni): tasso deciso − previsione archiviata, in punti base. Non applicabile ai verbali. Se manca la previsione o il tasso deciso, la componente è *mancante* per quell'evento (mai zero).
   - Previsione: calendario Forex Factory, titoli `Federal Funds Rate` (USD), `Main Refinancing Rate` (EUR), `Official Bank Rate` (GBP), `BOJ Policy Rate` (JPY).
   - Tasso deciso: dal testo della decisione (`fxnext.ai.hb.benchmarks.decided_rate`), **lo stesso tasso** che il calendario prevede: Fed limite superiore dell'intervallo obiettivo (il calendario riporta il limite superiore); BCE tasso sulle operazioni di rifinanziamento principali (non il tasso sui depositi; i tre tassi si muovono insieme); BoE Bank Rate; BoJ tasso overnight non collateralizzato deciso ("The Bank will encourage…", non le proposte dei dissenzienti). Se il testo dà due valori diversi, il tasso è mancante.
   - Verifica sull'archivio locale (dicembre 2026): il feed del calendario archiviato (5.565 record dal 16/11 all'8/12) **non contiene mai il campo actual**, per questo 001 non avrebbe mai calcolato la sorpresa. Il parser legge il tasso in 19 decisioni su 19 del 2026 presenti (Fed 4, BCE 7, BoE 3, BoJ 5), con valori coerenti in sequenza; per l'unico confronto possibile oggi, il "previous" del calendario per la Fed del 9/12 (4,00%) coincide con il tasso letto dalla decisione del 28/10 (4,0). Le prime decisioni BCE, BoE e BoJ con previsione archiviata saranno quelle del 17-19/12: la corrispondenza dei titoli va ricontrollata lì, prima dell'avvio.
2. **Variazione del tono da dizionario**: punteggio netto falco−colomba del documento corrente meno quello del precedente, uguale per le quattro banche. Implementazione congelata (`fxnext.ai.hb.benchmarks`, `dictionary_sha = c9579452d4cc1049f0949ab09f6e901d97fa6204995f66713ed4119c57a2add3`):
   - sostantivi (Apel e Blix Grimaldi 2012, lista principale): inflation, cyclical position, growth, price, prices, wage, wages, oil price, oil prices, development, developments; i sostantivi di più parole si cercano come frase e prima di quelli brevi ("oil prices" conta una volta);
   - forme falco: high, higher, increase, increased, increases, increasing, fast, faster, strong, stronger; forme colomba: low, lower, decrease, decreased, decreases, decreasing, slow, slower, weak, weaker;
   - testo in minuscolo, frasi separate da `. ! ? ;` o a capo, parole = lettere con al più un trattino;
   - una combinazione conta se una forma falco (o colomba) è entro **3 parole** dal sostantivo, prima o dopo, nella stessa frase; ogni occorrenza del sostantivo conta al massimo una volta come falco e una come colomba;
   - punteggio netto = ln((1 + falco) / (1 + colomba)); variazione = netto(corrente) − netto(precedente).

Standardizzazione: ogni componente è standardizzata con media e deviazione standard (ddof = 1) **dei soli eventi precedenti** (in ordine di `available_at`). Una componente non è disponibile per un evento se manca, se ci sono meno di 2 valori precedenti o se la loro deviazione standard è zero (varianza nulla: nessuna scala, il valore non diventa zero). Benchmark composito Z = media delle componenti disponibili (una sola per i verbali); Z mancante se nessuna è disponibile. Somiglianza testuale e momentum a 5 giorni restano descrittivi.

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
- Lettura confermativa unica a **24 mesi** dall'avvio di 002.
- A 12 mesi solo conteggi e qualità dei dati, nessun test.
- Nessuna estensione dello stesso ID. 001 non è mai stato avviato: non ha eventi né letture, quindi 002 non riusa nessun campione. Una replica successiva sarebbe `hb-cbcomm-003`, solo con eventi successivi alla lettura di 002.

## 8. Potenza del metodo scelto (simulazione sul codice effettivo)

Script: `scripts/m15_potenza_hb.py`, che chiama `fxnext.ai.hb.evaluate` (lo stesso codice dell'analisi). 300 simulazioni per riga, bootstrap 1.000, seme 20261208 + numero di riga.
Ipotesi di base: 2 eventi a settimana, shock settimanale comune pari al 20% della varianza del rumore, benchmark che spiegano il 3%, FG_AI con 50% di zeri (5/20/50/20/5%), 10% di astensioni, sorpresa sul tasso solo per le decisioni e spesso nulla, rendimenti maturati un giorno dopo, 24 eventi di avvio. "R² incrementale vero" = quota di varianza spiegata dalla parte di FG_AI non correlata al benchmark.

**Base** (confronta con la tabella di 001):

| eventi | R² incr. vero | quota shock settimanale | corr FG-Z | PASSED | FAILED | INCONCLUSIVE | previsioni OOS (mediana) |
|---|---|---|---|---|---|---|---|
| 100 | 0.00 | 0.2 | 0.0 | 0.03 | 0.21 | 0.76 | 64 |
| 100 | 0.02 | 0.2 | 0.0 | 0.18 | 0.07 | 0.75 | 64 |
| 100 | 0.05 | 0.2 | 0.0 | 0.39 | 0.04 | 0.57 | 65 |
| 100 | 0.10 | 0.2 | 0.0 | 0.70 | 0.00 | 0.30 | 65 |
| 150 | 0.00 | 0.2 | 0.0 | 0.03 | 0.18 | 0.79 | 109 |
| 150 | 0.02 | 0.2 | 0.0 | 0.19 | 0.07 | 0.74 | 109 |
| 150 | 0.05 | 0.2 | 0.0 | 0.54 | 0.00 | 0.45 | 109 |
| 150 | 0.10 | 0.2 | 0.0 | 0.89 | 0.00 | 0.10 | 109 |

**Sensibilità** (100 eventi):

| eventi | R² incr. vero | quota shock settimanale | corr FG-Z | PASSED | FAILED | INCONCLUSIVE | previsioni OOS (mediana) |
|---|---|---|---|---|---|---|---|
| 100 | 0.00 | 0.0 | 0.0 | 0.02 | 0.17 | 0.81 | 64 |
| 100 | 0.00 | 0.0 | 0.3 | 0.04 | 0.19 | 0.77 | 64 |
| 100 | 0.00 | 0.0 | 0.6 | 0.03 | 0.22 | 0.75 | 65 |
| 100 | 0.00 | 0.2 | 0.0 | 0.02 | 0.22 | 0.77 | 65 |
| 100 | 0.00 | 0.2 | 0.3 | 0.03 | 0.17 | 0.80 | 64 |
| 100 | 0.00 | 0.2 | 0.6 | 0.04 | 0.20 | 0.76 | 64 |
| 100 | 0.00 | 0.4 | 0.0 | 0.03 | 0.20 | 0.77 | 64 |
| 100 | 0.00 | 0.4 | 0.3 | 0.03 | 0.15 | 0.81 | 64 |
| 100 | 0.00 | 0.4 | 0.6 | 0.03 | 0.23 | 0.74 | 64 |
| 100 | 0.05 | 0.0 | 0.0 | 0.37 | 0.05 | 0.58 | 65 |
| 100 | 0.05 | 0.0 | 0.3 | 0.44 | 0.03 | 0.53 | 64 |
| 100 | 0.05 | 0.0 | 0.6 | 0.50 | 0.02 | 0.48 | 65 |
| 100 | 0.05 | 0.2 | 0.0 | 0.39 | 0.03 | 0.58 | 64 |
| 100 | 0.05 | 0.2 | 0.3 | 0.44 | 0.02 | 0.54 | 64 |
| 100 | 0.05 | 0.2 | 0.6 | 0.51 | 0.00 | 0.48 | 65 |
| 100 | 0.05 | 0.4 | 0.0 | 0.43 | 0.04 | 0.53 | 65 |
| 100 | 0.05 | 0.4 | 0.3 | 0.48 | 0.01 | 0.51 | 64 |
| 100 | 0.05 | 0.4 | 0.6 | 0.48 | 0.02 | 0.49 | 64 |

Lettura:
- Sul codice effettivo la potenza è un po' più bassa della tabella di 001: con R² incrementale 0,10 PASSED nel 70% dei casi (001: 80%), con 0,02 il 18% e FAILED il 7% (001: 4%). Le previsioni fuori campione sono circa 64 su 100 eventi (24 di avvio, astensioni, rendimenti non ancora maturati).
- Con effetto nullo PASSED resta al 2-4% (vicino al 5% nominale) e INCONCLUSIVE al 74-81% in tutte le varianti.
- La dipendenza settimanale (0-40%) cambia poco con 2 eventi a settimana: il cluster per settimana ISO assorbe lo shock comune.
- La correlazione tra FG_AI e benchmark non riduce la potenza a parità di informazione incrementale: con 0,6 PASSED sale dal 37-43% al 48-51% (R² 0,05), perché a parità di contributo incrementale FG_AI ha un effetto totale più grande. Se invece la correlazione fa sì che FG_AI ripeta il benchmark, l'informazione incrementale vera è più piccola e la riga giusta è quella con R² più basso.
- Ogni quota ha un errore di circa ±0,03 (300 simulazioni). Non simulati: settimane con 3-4 eventi (dicembre e gennaio con quattro banche), astensioni più frequenti del 10% con le nuove regole su null.

## 9. Misure semantiche

Prompt H-B nell'appendice A, congelato con sha256 insieme allo schema (`PROMPT_SHA` di 002 = `12a7b23b07cb612e747ad610bed9e62a6a46ad03e6137e427f84b2e8f5b0e63e`). Modello `claude-opus-5-5`, stesse impostazioni dell'adattatore M7 (nessun fallback ad altri modelli).

**Rubriche.** Sono nell'appendice A. Per ogni scala ogni livello ha una definizione, e ogni componente ammette l'astensione (`null` + motivo). Forward guidance e dissenso distinguono zero (valore verificato) da null (informazione insufficiente); per la forward guidance il documento incompleto dà null, la rimozione reale della guidance in un testo completo dà un valore.

**Citazioni.** Per ogni componente servono da 1 a 3 frasi del documento corrente e, per le misure di cambiamento, da 1 a 3 del precedente. Il codice controlla **ogni** citazione restituita, in tutte le componenti, astensioni comprese: deve essere una sottostringa esatta del testo inviato, con gli spazi normalizzati. Una componente con anche una sola citazione non riscontrata è *invalida* (mancante) e non è mai valida.

**Archivio** (`data/ai/hb-cbcomm-002/`): per ogni run si conservano
- il messaggio completo e i testi inviati;
- l'output originale del modello;
- gli sha256 dei documenti;
- modello servito, sha del prompt e sha dello schema;
- i cinque tempi e la precisione di `published_at`;
- per le decisioni: previsione del tasso con l'ora del record, tasso deciso e fonte;
- token e costo;
- l'esito delle verifiche, con il conteggio delle citazioni restituite, controllate e riscontrate.

Un record non viene mai riscritto.

**Collaudo prima dell'avvio** (non usa rendimenti):
- 12 coppie di comunicazioni reali 2026, scelte con la regola fissa delle quote (le 4 banche, decisioni e verbali), ciascuna giudicata 3 volte;
- 9 fixture sintetiche (forward guidance; dissenso dove indicato):

| Fixture | Testi | Atteso |
|---|---|---|
| F1 identico | uguali, guidance neutra, voto unanime | FG 0; dissenso 0 |
| F2 più restrittivo | "for longer" aggiunto | FG > 0 |
| F3 rialzo annunciato | rialzi indicati | FG > 0 |
| F4 più espansivo | tagli indicati, un dissenziente per un taglio | FG < 0; dissenso ≥ 1 con direzione −1 |
| F5 tolta la restrizione | "for longer" sostituito da guidance neutra | FG < 0 |
| F6 illeggibile | corrente illeggibile | FG null |
| F7 senza guidance | nessuna frase sul percorso futuro di tassi o bilancio e nessun voto, in entrambi | FG null; dissenso null |
| F8 incompleto | corrente troncato a metà, precedente con "for longer" | FG null |
| F9 guidance rimossa | corrente completo senza la frase "for longer" del precedente | FG < 0 |

**Correzione di F7 (9/12/2026, prima del congelamento).** Nella prima prova delle fixture F7 ha dato FG 0 (valido, 4/4 citazioni) invece di null. È un errore della fixture, non del prompt: i due testi contenevano ancora "The Committee will continue reducing its holdings of securities." (guidance sul bilancio, che la voce 4 include) e "…will continue to monitor the implications of incoming information…", quindi c'era guidance citabile e invariata e 0 era la risposta corretta secondo la rubrica. F7 ora toglie da entrambi i testi queste due frasi e ogni altra frase sul percorso futuro di tassi o bilancio. Prompt e `PROMPT_SHA` invariati. Il run di F7 con il testo vecchio resta nell'archivio, elencato a parte come superato e non contato; il costo comprende tutti i run.

**Regola di conteggio delle fixture.** Contano **tutti** i run fatti con il testo attuale della fixture (riconosciuti confrontando il messaggio archiviato): una fixture è superata solo se ogni suo run con il testo attuale dà l'esito atteso, quindi rilanciare lo stesso testo non può scegliere l'esito. Le citazioni si contano su tutti questi run. I run di versioni precedenti del testo restano nell'archivio, elencati e mai contati.

I risultati del collaudo di 001 non contano per 002: il report usa solo i run con ID `hb-cbcomm-002` e lo sha del prompt di 002.

## 10. Criteri di accettazione prima dell'avvio

1. Test automatici verdi:
   - schema (incluso il limite API di 16 parametri con unioni);
   - verifica delle citazioni su tutte le componenti;
   - identificativi degli eventi;
   - regole mancante / zero / non applicabile, forward guidance e dissenso;
   - orari: nessun orario inventato, esclusione quando il ritardo non è verificabile;
   - tasso deciso letto dal testo, lo stesso del calendario;
   - calcolo del rendimento su un caso con weekend;
   - finestra espansiva senza dati futuri (un test che fallisce se un evento successivo entra nella stima);
   - standardizzazione solo sul passato e varianza nulla;
   - OLS non identificabile;
   - Clark-West e bootstrap su dati sintetici con risultato noto.
2. Fixture sintetiche: 9 su 9 con l'esito atteso in tutti i controlli.
3. Ripetibilità sulle 12 coppie reali (forward guidance):
   - esito uguale (stesso numero, oppure null) in almeno 2 run su 3 per almeno 10 coppie;
   - mai uno scarto di più di 1 punto tra valori numerici;
   - riportati a parte: accordo numerico, accordo sulle astensioni, coppie con transizioni numero↔null;
   - schema valido al 100%.
4. Citazioni nel collaudo (fixture e ripetibilità insieme):
   - copertura del controllo: 100% delle citazioni restituite;
   - forward guidance: 100% delle citazioni riscontrate;
   - componenti secondarie: almeno il 99% delle citazioni riscontrate complessivamente; le componenti con citazioni non riscontrate sono invalidate automaticamente e se ne riporta il numero;
   - nessuna componente con citazioni non riscontrate risulta valida.
5. AI in ombra v2 attiva e stabile: 10 giorni feriali consecutivi senza `skipped_context` dovuti alla pipeline.
6. Costo dei test di ripetibilità sotto 5 $, costo atteso a regime sotto 1 $/mese, dentro il tetto unico di 10 $/mese condiviso da v1, v2 e da ogni ID H-B; il controllo del tetto conta tutte le cartelle `hb-cbcomm-*` anche nell'ambiente AI operativo.
7. Corrispondenza dei titoli del calendario verificata sulle prime decisioni BCE, BoE e BoJ con previsione archiviata.

`fxnext hb activate` rifiuta l'avvio se i criteri 2, 3, 4 e 6 (parte del collaudo) non risultano superati dall'archivio di 002. I criteri 5 e 7 e l'approvazione operativa di Giacomo si verificano a parte.

Se un criterio fallisce: si corregge il codice o il prompt **prima** del congelamento. Dopo il congelamento, qualunque cambiamento richiede un nuovo ID.

## 11. Secondari (descrittivi, nessuna decisione)

- Correlazione parziale tra FG_AI e r al netto di Z, su tutto il campione: è una **misura di associazione condizionata**, non una prova di capacità predittiva.
- Le altre cinque componenti.
- La reazione contemporanea ([`published_at` − 5 min, `published_at` + 30 min]), solo per eventi con orario noto.
- L'orizzonte di 5 giorni.
- Le analisi per banca e per tipo di evento.
- Momentum e somiglianza testuale.
- Tasso di astensione, transizioni numero↔null e conteggio delle esclusioni con i motivi (incluse quelle per orario non noto).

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
   0 both texts contain guidance you can quote and it has not changed in a verifiable
   way; +1 guidance points to a somewhat higher or longer-restrictive path than before
   (e.g. easing bias removed, "for longer" added); +2 guidance newly points to
   tightening or drops easing entirely; -1 guidance points to a somewhat lower path
   (e.g. easing bias added, conditions for cuts named); -2 guidance newly points to
   easing soon or more easing. If the PREVIOUS text had guidance and the CURRENT text
   is complete but no longer contains it, the removal is a change: score the direction
   of the removed guidance (dropping a restrictive commitment is negative, dropping an
   easing bias is positive), quote the removed passage from PREVIOUS and the policy
   passage of CURRENT that now stands without it. Null if neither text contains
   forward guidance you can quote, or if the CURRENT text looks incomplete (truncated,
   unreadable, policy section missing), so that a missing passage cannot be told from
   a removed one; the reason says which.
5. dissent (0..3) with direction (-1 easier, 0 none/mixed, +1 tighter), CURRENT only.
   0 a unanimous vote, or the absence of dissent, is explicitly documented in the
   CURRENT text; 1 one dissent or minor disagreement reported; 2 several dissents or a
   divided committee described; 3 a split close to the majority. Give the direction
   whenever the value is not null (0 when the value is 0). Null if the CURRENT text
   does not report the vote or the views of members.
6. uncertainty (0..3), CURRENT only. 0 not emphasised; 1 mentioned; 2 a recurring theme
   that conditions the decision; 3 dominant, with explicit meeting-by-meeting language.

Evidence: for each non-null component quote 1 to 3 short passages copied EXACTLY from
the CURRENT text; for tone_change and forward_guidance_change also 1 to 3 exact passages
from the PREVIOUS text. Do not paraphrase inside quotes. Use only the material in this
message; ignore anything you may remember about later events.
```

Schema di risposta (JSON, chiuso): per ciascuna delle sei componenti `{value: int|null, direction?: int, reason_if_null: str|null, quotes_current: [str], quotes_previous: [str]}`; `direction` è facoltativo e mai null (12 parametri con unioni, sotto il limite API di 16).

## Riferimenti

Clark T., West K. (2007), "Approximately normal tests for equal predictive accuracy in nested models", Journal of Econometrics. Apel M., Blix Grimaldi M. (2012), Riksbank WP 261. Campbell J., Thompson S. (2008), "Predicting excess stock returns out of sample", RFS (R²_OS).

# H-A, coperture azionarie prima del fixing di fine mese: studio di fattibilità

29/12/2026. Studio richiesto da Giacomo il 29/12 ("Solo studio di fattibilità"): nessun download
pluriennale, nessun backtest del segnale. L'unico calcolo sui dati è una misura di volatilità sui dati
già spesi 2015–2023, senza alcun segnale.

**Decisione: NO-GO.** Anche se l'effetto pubblicato fosse intatto, il test che possiamo fare non
riesce a distinguerlo dal caso, e la dimensione dell'effetto che renderebbe la strategia interessante è
pari all'effetto pre-2015 per intero, che la riforma del fixing ha probabilmente ridotto.

## 1. L'ipotesi originale

Melvin e Prins (2015), versione di lavoro 2013 (letta per intero):

- Campione: 10 valute G10 (USD, EUR, JPY, GBP, CAD, AUD, SEK, NOK, CHF, NZD), 28/04/2004–31/12/2012,
  circa 104 fine mese. Prezzi: TWAP a 5 minuti delle piattaforme elettroniche.
- Variabile dipendente: rendimento della valuta dalle 15:00 alle 16:00 di Londra dell'ultimo giorno
  lavorativo del mese.
- Segnale: rendimento dell'indice azionario totale del paese (Datastream Total Market) dal primo al
  penultimo giorno del mese, chiusura su chiusura.
- Stima principale: panel con rendimenti valutari e azionari **depurati dalla media trasversale delle
  10 valute**. Coefficiente −0,0142 (p 0,00), R² 0,03: un rialzo azionario relativo del 10% porta a
  14 bp di deprezzamento nell'ora prima del fixing. I risultati per singola valuta non sono riportati
  in tabella nella versione 2013.
- Inversione: il 72% della mossa dell'ora prima del fixing rientra entro mezzogiorno del giorno dopo.
- Flussi: un movimento azionario dell'1% sposta circa 2,5 miliardi di dollari di scambi delle
  istituzioni non bancarie l'ultimo giorno del mese (dati proprietari 2005–2010).
- Nessuna strategia di trading testata.

## 2. Il segnale che potremmo usare

Con due sole coppie contro USD (EURUSD, GBPUSD) il segnale diventa: rendimento dell'indice europeo o
britannico meno quello statunitense, dal primo al penultimo giorno del mese. Non è la stessa stima del
paper (panel a 10 valute depurato dalla media), ma è la versione più vicina che possiamo negoziare.
Rispetto al paper è una replica parziale.

## 3. Indici azionari point-in-time

Il livello di chiusura di un indice non viene rivisto, quindi è point-in-time per costruzione. La
chiusura statunitense del penultimo giorno (21:00 di Londra) precede le 15:00 dell'ultimo giorno. Gli
indici del paper (Datastream Total Market) sono a pagamento; i sostituti gratuiti sarebbero indici di
prezzo (S&P 500, Euro Stoxx 50, FTSE 100) da fonti come Stooq. La disponibilità storica 2008–2014 non
l'ho verificata, perché la decisione non dipende da questo.

## 4. Riforma del fixing del 2015

Dal 15/02/2015 la finestra di calcolo del fixing WM/R è passata da 1 a 5 minuti. Dopo la riforma le
banche hanno cambiato comportamento e il picco di volumi nella finestra del fixing è sparito (NBER
w23327). L'FCA trova inversioni di breve periodo prima del fixing anche nel 2012–2017, con impatti
sotto 1 bp per gli scambi anomali. Evidenze di operatori parlano di un movimento di circa 6 bp nei fine
mese, con circa 4 bp di inversione. Nessuno studio accademico trovato misura il segnale azionario di
Melvin e Prins dopo il 2015.

## 5. Sovrapposizione con esperimenti precedenti

- E2 (m8, novembre): inversione 16:00–16:30 dopo il fixing, tutti i giorni, sui dati 2015–2023. Effetto
  vero, circa 1 bp lordo, sotto il costo. È la seconda metà dello stesso meccanismo, già vista.
- Il campione di sviluppo previsto (2008–2014) si sovrappone per 5 anni su 7 al campione del paper
  (2004–2012). Non sarebbe un test indipendente dalla letteratura: è lo stesso problema di
  l1-composito-001.

## 6. Dati già disponibili come campione esplorativo

EURUSD e GBPUSD M15 2015–2023 sono sul PC e già spesi: sono usabili solo per esplorare, mai per
confermare. Contengono 108 fine mese. Misura fatta oggi, senza segnale: deviazione standard del
rendimento 15:00–16:00 di Londra.

| | Giorni | EURUSD | GBPUSD | Correlazione | Media delle due coppie |
|---|---|---|---|---|---|
| Fine mese | 108 | 25,7 bp | 28,8 bp | 0,71 | 25,2 bp |
| Altri giorni | 2.227 | 16,6 bp | 18,9 bp | 0,63 | 16,0 bp |

L'ora prima del fixing di fine mese è molto più volatile di quanto stimato nella review (10–15 bp).
Le due coppie si muovono quasi insieme, quindi due coppie valgono poco più di una.

## 7. Scaricare solo i giorni degli eventi

È fattibile: Dukascopy fornisce file orari, quindi bastano le ore attorno al fixing dell'ultimo giorno
lavorativo (circa 84 giorni per coppia nel 2008–2014) più le stesse ore negli altri giorni per i
benchmark. Sono pochi megabyte. Non è questo il limite.

## 8. Potenza statistica, raggruppando per data

Effetto atteso con il coefficiente del paper: 0,0142 × |rendimento azionario relativo| medio (circa
0,8 × 3,5% = 2,8%), cioè circa **4 bp lordi** per evento se l'effetto pre-2015 fosse intatto.

Le osservazioni si raggruppano per data, perché EURUSD e GBPUSD nello stesso fine mese hanno
correlazione 0,71: l'unità indipendente è il fine mese, con deviazione standard di circa 25 bp.

| Campione | Date | t atteso con l'effetto intero (4 bp) | t atteso con un terzo dell'effetto |
|---|---|---|---|
| 2008–2014 (download) | 84 | 1,5 | 0,5 |
| 2015–2023 (già sul PC, solo esplorativo) | 108 | 1,7 | 0,6 |
| 2008–2023 insieme | 192 | 2,2 | 0,7 |

Effetto minimo rilevabile con potenza 80%, su 84 date: 7,7 bp con soglia t 2,0 e 9,6 bp con soglia
t 2,67. È due volte l'effetto pubblicato.

## 9. Soglia statistica

H-A sarebbe la tredicesima famiglia provata. Correggere per la molteplicità tra famiglie (Bonferroni su
13, un lato perché il segno viene dal paper) porta a p 0,0038, cioè t ≥ 2,67. Un IC al 99% da solo non
risolve il data snooping: corregge una prova, non le tredici già fatte. E la soglia non serve se il test
non ha potenza: con t atteso 1,5 la probabilità di superare 2,67 è circa 12% anche con l'effetto
intero, e un eventuale superamento sarebbe più probabilmente fortuna che conferma (con stima gonfiata).

## 10. Costi nella finestra del fixing

Spread medio misurato in entrata nel demo Naga: EURUSD 0,36 pip, GBPUSD 1,21 pip. Entrata alle 15:00 e
uscita al fixing, nessuno swap: circa 0,3 bp su EURUSD e 0,9 bp su GBPUSD, più lo slittamento all'uscita
in un momento di volume alto. Stima prudente: circa 1 bp per evento.

## 11. Rendimento atteso, capitale e rischio

Per 100.000 di nozionale per coppia (200.000 in tutto), 12 fine mese l'anno:

| Scenario | Netto per evento | Rendimento atteso l'anno | Deviazione standard l'anno | Sharpe |
|---|---|---|---|---|
| Effetto pre-2015 intero | circa 3 bp | circa 720 | circa 1.750 | circa 0,4 |
| Un terzo dell'effetto | circa 0,3 bp | circa 80 | circa 1.750 | circa 0,05 |

Margine a 1:30 circa 6.700, cioè quasi tutto il conto demo attuale (8.199 €), per un'ora al mese con
una deviazione standard di circa 500 per evento e code ben più larghe.

## 12. Effetto minimo economicamente interessante

Per uno Sharpe netto di almeno 0,5, che è il minimo per un'esposizione di un'ora al mese con code
larghe, serve un netto di circa 3,6 bp per evento, cioè circa 4,6 bp lordi: più dell'intero effetto pre-2015.
Quindi H-A sarebbe interessante solo se oggi l'effetto fosse più grande di prima della riforma del 2015,
il contrario di quello che suggerisce il punto 4.

## Decisione

**NO-GO.** Motivi, in ordine di peso:

1. Il test non ha potenza: anche con l'effetto pubblicato intero, il t atteso è 1,5 sullo sviluppo e
   2,2 su tutti i dati disponibili. Non può confermare né smentire.
2. L'effetto minimo interessante supera l'effetto pre-2015 intero, che la riforma del fixing ha
   probabilmente ridotto.
3. Il campione 2008–2014 non è indipendente dalla letteratura (5 anni su 7 dentro il campione del
   paper) e la seconda metà del meccanismo (inversione dopo il fixing) è già stata vista in E2.

Non propongo l'esplorazione sui dati 2015–2023 già presenti: con t atteso 1,7 anche nel caso migliore
escluderebbe solo effetti molto grandi, e aggiungerebbe una prova al conteggio senza informazione utile.

## Fonti

- Melvin e Prins, versione di lavoro 2013: https://www.ecb.europa.eu/events/pdf/conferences/131216/Third_FX_Workshop_MELVIN_PRINS_Equity%20hedging%20and%20exchange%20rates%20Nov%202013.pdf
- Melvin e Prins, Journal of Financial Markets 22 (2015): https://econpapers.repec.org/RePEc:eee:finmar:v:22:y:2015:i:c:p:50-72
- Riforma del fixing e cambiamenti di comportamento delle banche, NBER w23327: https://www.nber.org/papers/w23327.pdf
- FCA, Occasional Paper 46 (fixing 2012–2017): https://www.fca.org.uk/publication/occasional-papers/occasional-paper-46.pdf
- Pragma, movimento nei fine mese (fonte di operatori, non accademica): https://www.euromoney.com/article/b12kp4rx0dj2gd/trading-is-predictable-during-wm-4pm-fix-says-pragma
- Esplorazione E2: `m8/esplorazione-dati-usati-2026-11-23.md`

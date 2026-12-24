# Informativa sulla privacy

*Questa pagina è una traduzione. In caso di discordanza fa fede la versione francese
([/confidentialite](/confidentialite)).*

*Ultimo aggiornamento: 23 dicembre 2026*

OhMyWind è un pianificatore di navigazione a vela open source, disponibile su
[ohmywind.fr](https://ohmywind.fr) e sotto forma di applicazione mobile. Il titolare del
trattamento è l'associazione Libramer (associazione senza scopo di lucro di diritto
francese, legge del 1901, RNA W751285736), con sede legale in 51 rue Fondary, 75015
Parigi, Francia. Per qualsiasi domanda relativa alla
presente informativa: [contact@ohmywind.fr](mailto:contact@ohmywind.fr).

Il principio generale: **OhMyWind non cerca di sapere chi è Lei**. Non ci sono account
utente, né strumenti di misurazione del pubblico. Ciò che l'applicazione invia serve a
rispondere alla richiesta in corso. Solo due cose sono conservate, entrambe descritte più
avanti: le segnalazioni sulle correnti che sceglie di inviarci e i registri tecnici.

## Che cosa l'applicazione non fa

- Nessun account, nessuna registrazione, nessun identificativo.
- Nessun cookie di tracciamento, nessun tracciante pubblicitario.
- Nessun SDK di analisi, di misurazione del pubblico o di segnalazione degli arresti
  anomali.
- Nessuna rivendita né condivisione commerciale dei dati, con nessuno.

## Dati trattati

### Posizione geografica

Se lo si autorizza, la posizione serve a centrare la mappa, a mostrare le previsioni in
quel punto e a ordinare i luoghi vicini durante una ricerca. Viene trasmessa ai servizi
elencati di seguito per il tempo necessario a rispondere alla richiesta. Non la
conserviamo, se non arrotondata in una segnalazione che ci invia (vedere più avanti); le sue coordinate possono comparire, per 7 giorni al massimo, nel registro tecnico
del servizio di inoltro descritto più avanti. L'autorizzazione è facoltativa e revocabile in qualsiasi momento
nelle impostazioni del browser o del telefono.

### Piani di navigazione e impostazioni

Gli spot, i punti di passaggio, le polari della barca e le preferenze sono memorizzati
**localmente sul dispositivo** (archiviazione locale del browser o dell'applicazione).
Cancellare i dati del sito nel browser (o i dati dell'applicazione nelle impostazioni
del telefono) elimina tutto.

Che cosa esce dal dispositivo, e perché:

- **Un luogo aperto sulla mappa**, o la posizione se la si è autorizzata: le sue
  coordinate vengono inviate a Open-Meteo per le previsioni e al backend OhMyWind per la
  linea di costa, la marea e le correnti.
- **Una rotta che si stima o si confronta**: le sue coordinate vengono inviate a
  Open-Meteo e al backend OhMyWind per le previsioni, la marea e le correnti lungo il
  percorso. Per una stima di traversata, il backend riceve anche la data di partenza o di
  arrivo, la barca (tipo di barca o polare), il coefficiente di prestazione e i modelli
  scelti, ed esegue il calcolo in memoria.

### Con un assistente IA

Se usa OhMyWind da un assistente (Claude, ChatGPT, Vibe o un altro), è l'assistente a
scriverci, non il Suo dispositivo. Invia al backend OhMyWind ciò che serve per rispondere: i
luoghi o i punti di passaggio, le date, la barca (tipo di barca o polare) e i limiti che Lei
gli ha indicato, come il pescaggio, l'altezza delle onde o la navigazione notturna. Non
chiediamo né il Suo nome, né il Suo account, né la Sua conversazione. Il calcolo avviene in
memoria, come per l'applicazione.

La risposta torna all'assistente. Ciò che Lei gli scrive, e ciò che esso conserva, ricade
nell'informativa sulla privacy del suo fornitore.

### Le Sue segnalazioni sulle correnti

Nella pagina «La sua segnalazione» può dirci che cosa ha visto della corrente in un luogo.
Nulla parte finché non preme «Invia». Allora riceviamo, e conserviamo:

- le Sue risposte, con la velocità e la precisazione se le aggiunge;
- il luogo e l'ora di cui parla. Se quel luogo è la Sua stessa posizione, viene arrotondato
  a circa un chilometro prima di lasciare il dispositivo;
- ciò che l'applicazione annunciava in quel punto, da sei ore prima a sei ore dopo;
- la versione e la lingua dell'applicazione.

Non vi aggiungiamo né il Suo nome, né il Suo indirizzo IP, né la Sua rotta, né la Sua barca,
né alcun identificativo del Suo dispositivo. Non scriva nulla di personale nella
precisazione. Queste segnalazioni servono a verificare le nostre correnti e non sono
trasmesse a nessun altro.

Sono conservate per **dodici mesi**, poi cancellate automaticamente, in uno spazio privato
ospitato da Hugging Face negli Stati Uniti. Ogni segnalazione porta un numero estratto a
caso, mostrato dopo l'invio: scriva a [contact@ohmywind.fr](mailto:contact@ohmywind.fr) con
quel numero per leggerla o farla cancellare prima. Senza il numero, non possiamo sapere
quale segnalazione è la Sua.

Senza rete, la segnalazione attende sul dispositivo e parte alla prossima apertura con la
rete. Se non è potuta partire entro quattro settimane, viene abbandonata.

## Registri tecnici

Il backend OhMyWind scrive una riga per richiesta: il metodo, il percorso senza i suoi
parametri (per esempio `/api/v1/passage`), lo stato della risposta, la sua durata, la
sua dimensione e un'impronta breve calcolata a partire dall'indirizzo del chiamante, che
serve soltanto a individuare un abuso. Questa impronta dipende da una chiave estratta a caso
ogni giorno e mai scritta: non permette né di risalire all'indirizzo, né di seguire un
chiamante da un giorno all'altro. Non vi scrive mai un indirizzo IP, coordinate,
testo di ricerca né una rotta. Per limitare il numero di richieste al minuto, l'indirizzo
è tenuto in memoria per la durata di questo limite, senza essere scritto da nessuna
parte. Per le segnalazioni sulle correnti, limitate al giorno, è tenuta in memoria per 24
ore soltanto un'impronta dell'indirizzo, inutilizzabile altrove.

Il servizio di inoltro posto davanti al backend, gestito da Cloudflare, conserva per 7
giorni al massimo un registro tecnico di ogni richiesta: l'indirizzo web richiesto, per
intero, e informazioni tecniche sul chiamante fornite da Cloudflare, che possono
includere il suo indirizzo IP. Per le richieste di linea di costa, marea e correnti
intorno a un luogo, questo indirizzo web contiene le coordinate del luogo. Il contenuto
delle richieste non vi compare: i punti di passaggio, la data e la barca di una stima
non vi figurano mai. Questo registro serve a diagnosticare i guasti e non è utilizzato
per nient'altro; si cancella da sé.

## Servizi terzi

Per funzionare, l'applicazione si appoggia ai servizi seguenti. Come per qualsiasi
richiesta Internet, ciascuno di essi vede l'indirizzo IP; la tabella indica i dati
applicativi trasmessi in aggiunta.

| Servizio | Dati trasmessi | Finalità |
| --- | --- | --- |
| [Cloudflare](https://www.cloudflare.com/privacypolicy/) | Richieste verso il sito e verso il backend OhMyWind; registro delle richieste inoltrate, 7 giorni al massimo (vedere «Registri tecnici») | Hosting del sito; inoltro verso il backend |
| Backend OhMyWind, ospitato da [Hugging Face](https://huggingface.co/privacy) | Coordinate dei luoghi aperti e delle rotte consultate; per una stima, punti di passaggio, data, barca e impostazioni; le Sue segnalazioni sulle correnti, conservate dodici mesi (vedere «Le Sue segnalazioni sulle correnti») | Linea di costa, marea e correnti; calcolo del piano di traversata; verifica delle correnti |
| [Open-Meteo](https://open-meteo.com/en/terms) (forecast, marine, geocoding) | Coordinate dei luoghi e delle rotte consultati; testo delle ricerche di luoghi, se Photon non risponde | Previsioni di vento, onde e maree; ricerca di luoghi di riserva |
| [Photon (Komoot)](https://photon.komoot.io) | Testo delle ricerche di luoghi e, se nota, una posizione arrotondata (quella dell'utente se autorizzata, oppure un punto della mappa visualizzata) | Ricerca di luoghi, ordinati per vicinanza |
| [Nominatim / OpenStreetMap](https://osmfoundation.org/wiki/Privacy_Policy) | Coordinate del punto in cui si crea uno spot; area di mappa visualizzata, sui rari dispositivi che non possono mostrare lo sfondo cartografico abituale | Nome del luogo (geocodifica inversa); sfondo cartografico di riserva |
| [OpenFreeMap](https://openfreemap.org/privacy/) | Area di mappa visualizzata | Sfondi cartografici (tasselli) |
| [OpenSeaMap](https://www.openseamap.org/index.php?id=imprint) | Area di mappa visualizzata, quando il livello dei segnalamenti è attivo | Segnalamenti marittimi in sovrapposizione (boe, mede, fari) |
| [Ko-fi](https://more.ko-fi.com/privacy) | Nulla, salvo che si scelga di cliccare sul link di sostegno | Donazioni |

Questi servizi sono responsabili del trattamento tecnici e indipendenti, disciplinati
dalle rispettive informative sulla privacy (link nella tabella). Alcuni sono gestiti da
società stabilite al di fuori dell'Unione europea, in particolare Cloudflare e Hugging
Face, negli Stati Uniti.

I caratteri tipografici sono serviti da ohmywind.fr: visualizzare una pagina non invia
alcuna richiesta a Google Fonts e quindi nessun indirizzo IP.

## Autorizzazioni dell'applicazione mobile

L'applicazione mobile richiede una sola autorizzazione: la **posizione**, delegata al
sito web per gli usi descritti sopra. È facoltativa: l'applicazione funziona anche
senza, basta allora cercare un luogo manualmente.

## I Suoi diritti

Ai sensi del GDPR, Lei dispone dei diritti di accesso, rettifica, opposizione e
cancellazione. Una segnalazione sulle correnti si legge o si cancella su richiesta, con il
suo numero. Per il resto, OhMyWind non tiene account e il registro del servizio di inoltro
si cancella da sé entro 7 giorni al massimo: l'essenziale si esercita direttamente sul
dispositivo,
cancellando i dati del sito o dell'applicazione. Per qualsiasi domanda o richiesta:
[contact@ohmywind.fr](mailto:contact@ohmywind.fr).

## Aggiornamento della presente informativa

Ogni modifica sarà pubblicata su questa pagina, con aggiornamento della data in testa
al documento.

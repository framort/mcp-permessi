# mcp-permessi

**Un assistente AI chiede. Il server decide, chiede conferma alla persona e annota tutto.**

![La demo: una richiesta ammessa, una respinta e il registro](immagini/copertina.png)

Un server [MCP](https://modelcontextprotocol.io) vero e funzionante, costruito con l’SDK ufficiale Python, sopra un **magazzino inventato**. Serve a mostrare, in poche righe leggibili, come si mette un assistente AI davanti a dei dati senza dargli carta bianca.

## Provala nel browser

**[Provala nel browser](https://framort.github.io/mcp-permessi/)**: scegli chi sei, tocca una richiesta e guarda ogni controllo, la domanda di conferma e il registro. Non si installa niente. Lì l’assistente è **simulato**, con risposte preparate; le regole sono quelle del server.

[![La pagina di prova: a sinistra la conversazione con la domanda di conferma, a destra i controlli uno per uno](immagini/pagina.jpg)](https://framort.github.io/mcp-permessi/)

## Provalo

Serve Python 3.11 o più recente.

```bash
git clone https://github.com/framort/mcp-permessi.git
cd mcp-permessi
python -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/mcp-permessi-demo
```

Su Windows, al posto di `.venv/bin/` si scrive `.venv\Scripts\`.

L’ultimo comando è la demo. Avvia il server come processo separato, fa una richiesta ammessa, una respinta, una modifica con anteprima e conferma, ripete il codice usato e stampa il registro. Con `--chiedimi` la conferma la dai tu.

## Le regole

| Ruolo | Legge | Modifica | Legge il registro |
|---|---|---|---|
| lettura | tutti i sistemi | no | no |
| addetto | tutti i sistemi | solo sviluppo | no |
| responsabile | tutti i sistemi | solo sviluppo | sì |

- **In produzione e in collaudo non si scrive mai**, qualunque sia il ruolo.
- **Identità per persona**: la fissa la chiave con cui si avvia il server, non quello che scrive l’assistente. Il server conserva solo l’impronta della chiave.
- **Anteprima, poi conferma**: l’anteprima non modifica niente e rilascia un codice che vale una volta, scade ed è legato a chi l’ha chiesta. La conferma fa comparire una domanda alla persona.
- **Registro**: ogni chiamata a uno strumento, anche quelle rifiutate. I testi liberi non vengono scritti.
- **Limite**: 30 richieste al minuto per persona (valore di esempio). Una conferma conta una volta sola, anche se la risposta arriva con un secondo messaggio.
- **Vietato per difetto**: ciò che non è scritto nelle regole è negato.

## Come funziona

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="immagini/schema-scuro.svg">
  <img src="immagini/schema-chiaro.svg" width="560" alt="Schema: assistente, controllo, registro, anteprima e conferma, magazzino">
</picture>
</p>

| File | Cosa fa |
|---|---|
| [`politica.py`](src/mcp_permessi/politica.py) | Le regole: dati e una funzione senza effetti |
| [`server.py`](src/mcp_permessi/server.py) | Gli strumenti e l’unico punto di passaggio (un middleware) |
| [`magazzino.py`](src/mcp_permessi/magazzino.py) | Dati finti, anteprime e conferme |
| [`identita.py`](src/mcp_permessi/identita.py), [`limite.py`](src/mcp_permessi/limite.py), [`registro.py`](src/mcp_permessi/registro.py) | Chi sei, quante volte, cosa è successo |

Il controllo sta in un middleware: gira prima di qualunque strumento, quindi aggiungendone uno nuovo non ci si può dimenticare di proteggerlo. Se il registro non si può scrivere, non si esegue niente.

## Collegarlo a un assistente

Chiavi di prova: `chiave-finta-anna` (lettura), `chiave-finta-bruno` (addetto), `chiave-finta-carla` (responsabile).

Con Claude Code, usando il percorso completo del Python nell’ambiente creato sopra:

```bash
claude mcp add --env MCP_CHIAVE=chiave-finta-bruno --transport stdio magazzino \
  -- /percorso/mcp-permessi/.venv/bin/python -m mcp_permessi.server
```

Con gli assistenti che leggono un file di configurazione:

```json
{
  "mcpServers": {
    "magazzino": {
      "command": "/percorso/mcp-permessi/.venv/bin/python",
      "args": ["-m", "mcp_permessi.server"],
      "env": { "MCP_CHIAVE": "chiave-finta-bruno", "MCP_REGISTRO": "/percorso/registro.jsonl" }
    }
  }
}
```

Poi chiedi, per esempio: «Quanti guanti ci sono in produzione?» e «Porta la giacenza di ART-002 a 20 in produzione».

La conferma usa la funzione MCP chiamata *elicitation*. Se l’assistente non la supporta, leggere funziona e **ogni modifica viene rifiutata**.

## Test

```bash
.venv/bin/python -m pip install -e ".[test]"
.venv/bin/python -m pytest
```

Le prove parlano col server attraverso il protocollo e tentano di aggirarlo: identità dichiarata negli argomenti, nome del sistema scritto in modo diverso, codice riusato, inventato, scaduto o di un’altra persona, dati cambiati mentre si decide, quantità non valide, strumenti inesistenti, troppe richieste.

### La pagina di prova

La pagina (cartella [`pagina`](pagina)) non ha una copia a mano delle regole: legge `regole.json`, esportato dal server. Un test in Node controlla che risponda come il server, e `pytest` che il file esportato sia aggiornato.

```bash
node --test tests/pagina.test.mjs      # serve Node 24
python strumenti/esporta_regole.py     # dopo aver cambiato le regole
```

## Cosa questo esempio non fa

- La chiave sta in una variabile d’ambiente: chi la possiede è quella persona. Un servizio condiviso userebbe l’accesso aziendale.
- La risposta alla conferma passa dall’assistente: ci si fida che il suo programma mostri la domanda alla persona.
- Dati, anteprime e conteggio delle richieste stanno in memoria.
- Il registro è un file di testo: non si accorge se qualcuno lo ritocca.

## Licenza

MIT. Scritto da [Francesco Mortillaro](https://mp-software.org).

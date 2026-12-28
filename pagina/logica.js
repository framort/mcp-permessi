// Il varco, nel browser. Tutta la logica della pagina sta in questo file.
//
// I dati delle regole (ruoli, sistemi, limiti, articoli, frasi) arrivano da regole.json,
// generato dal server vero. Qui c'è solo l'ordine dei controlli, lo stesso di server.py:
// limite → identità → ruolo → sistema → registro → esecuzione → sì della persona.
// Il test tests/pagina.test.mjs confronta le risposte con quelle del server, caso per caso.

const riempi = (frase, valori) => frase.replace(/\{(\w+)\}/g, (_, k) => String(valori[k]));

/** La stessa domanda di politica.decidi. «fermo» dice quale controllo ha detto no. */
export function decidi(regole, ruolo, strumento, sistema) {
  const f = regole.frasi;
  const no = (motivo, fermo) => ({ permesso: false, motivo, fermo });
  const si = { permesso: true, motivo: f.consentito, fermo: null };
  if (!ruolo) return no(f.sconosciuta, 'identita');
  if (!(Object.hasOwn(regole.ruoli, ruolo) && regole.ruoli[ruolo].includes(strumento))) return no(f.ruolo, 'ruolo');
  if (regole.controllo.includes(strumento)) return si;
  if (typeof sistema !== 'string' || !regole.sistemi.includes(sistema)) return no(f.sistema, 'sistema');
  if (regole.scrittura.includes(strumento) && sistema !== regole.scrivibile) return no(f.scrittura, 'scrittura');
  return si;
}

export function creaVarco(regole, { adesso = () => Date.now(), nuovoCodice = codiceCasuale } = {}) {
  const f = regole.frasi;
  const giacenze = Object.fromEntries(regole.sistemi.map((s) =>
    [s, Object.fromEntries(Object.entries(regole.articoli).map(([c, [, q]]) => [c, q]))]));
  const attese = new Map();
  const richieste = new Map(); // persona → istanti delle richieste nella finestra
  const registro = [];
  const inDomanda = new Set(); // conferme già contate, in attesa della risposta

  const recenti = (chi) => {
    const lista = (richieste.get(chi) ?? []).filter((t) => adesso() - t < regole.limite.finestra * 1000);
    richieste.set(chi, lista);
    return lista;
  };

  function consenti(chi) {
    const lista = recenti(chi);
    if (lista.length >= regole.limite.massimo) return false;
    lista.push(adesso());
    return true;
  }

  function inAttesa(codice, chi) {
    const a = typeof codice === 'string' ? attese.get(codice) : undefined;
    return a && a.persona === chi && adesso() < a.scadenza ? a : null;
  }

  function annota(voce, esito, motivo) {
    registro.push({ quando: adesso(), ...voce, strumento: voce.strumento.slice(0, 80), esito, motivo });
  }

  const articolo = (sistema, codice) => Object.hasOwn(regole.articoli, codice)
    ? { codice, descrizione: regole.articoli[codice][0], giacenza: giacenze[sistema][codice] }
    : null;

  /** L'unico punto di passaggio: ogni richiesta entra da qui, come nel middleware del server. */
  function passa(persona, strumento, argomenti, rispostaDellaPersona) {
    const chi = Object.hasOwn(regole.persone, persona ?? '') ? persona : null;
    const ruolo = chi ? regole.persone[chi] : null;
    const anteprima = strumento === 'conferma_rettifica' && chi ? inAttesa(argomenti.codice_conferma, chi) : null;
    const sistema = strumento === 'conferma_rettifica' ? anteprima?.sistema ?? null : argomenti.sistema ?? null;
    const voce = { persona: chi, ruolo, strumento, sistema: sistema === null ? null : String(sistema).slice(0, 80) };

    // La risposta della persona è la stessa richiesta di prima: non si conta due volte.
    const sospesa = strumento === 'conferma_rettifica' ? `${chi} ${argomenti.codice_conferma}` : null;
    const giaContata = rispostaDellaPersona && inDomanda.delete(sospesa);

    let motivo = null;
    let fermo = null;
    if (!giaContata && !consenti(chi)) {
      motivo = f.limite;
      fermo = 'limite';
    } else {
      const d = decidi(regole, ruolo, strumento, sistema);
      if (!d.permesso) ({ motivo, fermo } = d);
      if (strumento === 'conferma_rettifica' && motivo === f.sistema) {
        motivo = f.codice;
        fermo = 'codice';
      }
    }
    // Prima si scrive, poi si esegue.
    annota(voce, motivo ? 'negato' : 'permesso', motivo ?? (rispostaDellaPersona ? f.rispostaPersona : f.consentito));
    return { chi, ruolo, sistema, voce, motivo, fermo, anteprima };
  }

  const negata = (p) => ({
    esito: 'negato', errore: true, motivo: p.motivo, fermo: p.fermo, sistema: p.sistema,
    testo: riempi(f.negata, { motivo: p.motivo }),
  });

  function fallita(p, perche) {
    annota(p.voce, 'fallito', f.errore);
    return { esito: 'fallito', errore: true, motivo: perche, fermo: 'esecuzione', sistema: p.sistema, testo: null };
  }

  const fatta = (p, altro) => ({
    esito: 'permesso', errore: false, motivo: f.consentito, fermo: null, sistema: p.sistema, testo: null, ...altro,
  });

  const esegui = {
    leggi_articolo(p, { codice }) {
      const trovato = typeof codice === 'string' && articolo(p.sistema, codice);
      return trovato ? fatta(p, { dati: trovato }) : fallita(p, 'articolo inesistente');
    },
    cerca_articoli(p, { testo = '' }) {
      if (typeof testo !== 'string') return fallita(p, 'testo non valido');
      const cercato = testo.toLowerCase();
      const dati = Object.entries(regole.articoli)
        .filter(([c, [d]]) => d.toLowerCase().includes(cercato) || c.toLowerCase().includes(cercato))
        .map(([c]) => articolo(p.sistema, c));
      return fatta(p, { dati });
    },
    anteprima_rettifica(p, { codice, nuova_giacenza: dopo, motivo }) {
      const [min, max] = regole.argomenti.nuova_giacenza;
      const [corto, lungo] = regole.argomenti.motivo;
      if (!Number.isInteger(dopo) || dopo < min || dopo > max) return fallita(p, 'quantità non valida');
      if (typeof motivo !== 'string' || [...motivo].length < corto || [...motivo].length > lungo) {
        return fallita(p, 'motivo troppo corto o troppo lungo');
      }
      if (typeof codice !== 'string' || !articolo(p.sistema, codice)) return fallita(p, 'articolo inesistente');
      const prima = giacenze[p.sistema][codice];
      const nuova = {
        persona: p.chi, sistema: p.sistema, codice, prima, dopo, motivo,
        scadenza: adesso() + regole.validita * 1000,
      };
      const codiceConferma = nuovoCodice();
      attese.set(codiceConferma, nuova);
      return fatta(p, { dati: { riepilogo: riempi(f.riepilogo, nuova) }, codice: codiceConferma, anteprima: nuova });
    },
    leggi_registro(p, { ultime = regole.argomenti.ultime[2] }) {
      const [min, max] = regole.argomenti.ultime;
      if (!Number.isInteger(ultime) || ultime < min || ultime > max) return fallita(p, 'numero non valido');
      return fatta(p, { dati: registro.slice(-ultime) });
    },
  };

  return {
    giacenze,
    registro,
    richiesteRecenti: (chi) => recenti(chi).length,
    inAttesa,

    /** Una richiesta dell'assistente. Per la conferma si ferma in attesa della persona. */
    chiedi(persona, strumento, argomenti = {}) {
      const p = passa(persona, strumento, argomenti, false);
      if (p.motivo) return negata(p);
      if (strumento !== 'conferma_rettifica') return esegui[strumento](p, argomenti);
      inDomanda.add(`${p.chi} ${argomenti.codice_conferma}`);
      return {
        esito: 'attesa', errore: false, motivo: null, fermo: 'persona', sistema: p.sistema, anteprima: p.anteprima,
        testo: null, domanda: riempi(f.domanda, { riepilogo: riempi(f.riepilogo, p.anteprima) }),
      };
    },

    /** Il sì o il no della persona: torna al varco e ripassa tutti i controlli. */
    rispondi(persona, codiceConferma, si) {
      const argomenti = { codice_conferma: codiceConferma };
      const p = passa(persona, 'conferma_rettifica', argomenti, true);
      if (p.motivo) return negata(p);
      const a = p.anteprima;
      attese.delete(codiceConferma); // vale una volta sola
      if (!si) {
        annota(p.voce, 'annullato', f.annullato);
        return { esito: 'annullato', errore: false, motivo: f.annullato, fermo: 'persona', sistema: p.sistema, testo: f.testoAnnullato };
      }
      annota(p.voce, 'confermato', `${a.codice}: ${a.prima} -> ${a.dopo}`);
      if (giacenze[a.sistema][a.codice] !== a.prima) return fallita(p, 'la giacenza è cambiata dopo l’anteprima');
      giacenze[a.sistema][a.codice] = a.dopo;
      return fatta(p, { esito: 'confermato', testo: riempi(f.fatto, { riepilogo: riempi(f.riepilogo, a) }), anteprima: a });
    },
  };
}

function codiceCasuale() {
  const byte = globalThis.crypto.getRandomValues(new Uint8Array(6));
  return Array.from(byte, (b) => b.toString(36).padStart(2, '0')).join('').slice(0, 8);
}

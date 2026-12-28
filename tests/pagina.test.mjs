// La pagina deve rispondere come il server: stessi casi, stesso esito.
//   node --test tests/pagina.test.mjs
// I casi (tests/casi.json) li scrive strumenti/esporta_regole.py chiedendo al server vero.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { creaVarco, decidi } from '../pagina/logica.js';

const leggi = (percorso) => JSON.parse(readFileSync(new URL(percorso, import.meta.url), 'utf8'));
const regole = leggi('../pagina/regole.json');
const { decisioni, scenari } = leggi('./casi.json');

test(`le ${decisioni.length} decisioni della politica`, () => {
  assert.ok(decisioni.length > 200);
  for (const [ruolo, strumento, sistema, permesso, motivo] of decisioni) {
    const d = decidi(regole, ruolo, strumento, sistema);
    assert.deepEqual([d.permesso, d.motivo], [permesso, motivo], `${ruolo} ${strumento} ${JSON.stringify(sistema)}`);
  }
});

const senzaOra = (righe) => righe.map(({ quando, ...riga }) => riga);

for (const [nome, passi] of Object.entries(scenari)) {
  test(`come il server: ${nome}`, () => {
    let ora = 1_000_000;
    let n = 0;
    const codici = [];
    const varco = creaVarco(regole, { adesso: () => ora, nuovoCodice: () => `codice-${n++}` });
    const succede = (cosa) => {
      if (!cosa) return;
      ora += (cosa.secondi ?? 0) * 1000;
      if ('giacenza' in cosa) varco.giacenze[cosa.sistema][cosa.codice] = cosa.giacenza;
    };

    passi.forEach((p, i) => {
      succede(p.prima);
      const argomenti = { ...p.argomenti };
      if (argomenti.codice_conferma?.startsWith('$')) argomenti.codice_conferma = codici[argomenti.codice_conferma.slice(1)];
      const prima = varco.registro.length;

      let r = varco.chiedi(p.chi, p.strumento, argomenti);
      let domanda = null;
      if (r.esito === 'attesa') {
        domanda = r.domanda;
        succede(p.intanto);
        r = varco.rispondi(p.chi, argomenti.codice_conferma, p.si);
      }
      if (r.codice) codici.push(r.codice);

      const dati = p.strumento === 'leggi_registro' && r.dati ? senzaOra(r.dati) : r.dati ?? null;
      assert.deepEqual(
        { errore: r.errore, testo: r.testo, dati, domanda, registro: senzaOra(varco.registro.slice(prima)) },
        p.atteso,
        `passo ${i + 1}: ${p.strumento}`,
      );
    });
  });
}

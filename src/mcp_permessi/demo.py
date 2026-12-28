"""Dimostrazione: avvia il server vero come processo separato e gli parla via MCP.

    mcp-permessi-demo              risponde "sì" alla conferma da solo
    mcp-permessi-demo --chiedimi   la domanda di conferma la fa a te
"""

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path

from mcp import Client, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import ElicitResult


async def rispondi(_contesto, domanda):
    print(f"\n  ❓ Il server chiede alla persona:\n     {domanda.message}")
    if "--chiedimi" in sys.argv:
        si = input("     Scrivi s per confermare: ").strip().lower() == "s"
    else:
        print("     (nella demo risponde sì da sola; in un assistente rispondi tu)")
        si = True
    return ElicitResult(action="accept", content={"confermo": si})


async def prova(client, titolo, strumento, **argomenti):
    print(f"\n▶ {titolo}")
    print(f"  {strumento}({', '.join(f'{k}={v!r}' for k, v in argomenti.items())})")
    risultato = await client.call_tool(strumento, argomenti)
    testo = risultato.content[0].text if risultato.content else ""
    print(f"  {'⛔' if risultato.is_error else '✅'} {' '.join(testo.split())}")
    return risultato


async def demo() -> None:
    with tempfile.TemporaryDirectory() as cartella:
        registro = Path(cartella) / "registro.jsonl"
        parametri = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_permessi.server"],
            env={
                **os.environ,
                "MCP_CHIAVE": "chiave-finta-bruno",
                "MCP_REGISTRO": str(registro),
                "PYTHONIOENCODING": "utf-8",
                "FASTMCP_LOG_LEVEL": "WARNING",
            },
        )
        print("Magazzino inventato. Entra «bruno», ruolo addetto.")
        with open(os.devnull, "w") as silenzio:
            async with Client(stdio_client(parametri, errlog=silenzio), elicitation_callback=rispondi) as client:
                await prova(client, "Una lettura: ammessa", "leggi_articolo", sistema="produzione", codice="ART-002")
                await prova(
                    client, "Una modifica in produzione: respinta", "anteprima_rettifica",
                    sistema="produzione", codice="ART-002", nuova_giacenza=0, motivo="prova",
                )
                anteprima = await prova(
                    client, "La stessa in sviluppo: prima l'anteprima", "anteprima_rettifica",
                    sistema="sviluppo", codice="ART-002", nuova_giacenza=20, motivo="conta a scaffale",
                )
                codice = json.loads(anteprima.content[0].text)["codice_conferma"]
                await prova(client, "Poi la conferma", "conferma_rettifica", codice_conferma=codice)
                await prova(client, "Lo stesso codice una seconda volta: respinto", "conferma_rettifica", codice_conferma=codice)

        print("\n📒 Il registro (ci sono anche i no):")
        for riga in map(json.loads, registro.read_text(encoding="utf-8").splitlines()):
            print(
                f"  {riga['persona']:<6} {riga['strumento']:<20} {riga['sistema'] or '-':<11} "
                f"{riga['esito']:<10} {riga['motivo']}"
            )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    asyncio.run(demo())


if __name__ == "__main__":
    main()

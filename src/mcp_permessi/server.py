"""Server MCP con un solo punto di passaggio per tutte le richieste.

Il controllo sta in un middleware: gira prima di qualunque strumento, quindi
non si può dimenticare di applicarlo quando se ne aggiunge uno nuovo.

L'identità NON arriva dagli argomenti della richiesta (li scrive l'assistente,
che potrebbe scrivere qualsiasi cosa): la fissa la chiave di chi avvia il server.
"""

import os
from typing import Annotated

from mcp.server import MCPServer
from mcp.server.mcpserver import AcceptedElicitation, Elicit, ElicitationResult, Resolve
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import BaseModel, Field

from .identita import riconosci
from .limite import Limite
from .magazzino import Magazzino
from .politica import decidi
from .registro import Registro

SOLA_LETTURA = ToolAnnotations(read_only_hint=True)


class Conferma(BaseModel):
    confermo: bool = Field(description="Applicare la modifica?")


def _campo(risultato, nome: str, alias: str):
    if isinstance(risultato, dict):
        return risultato.get(alias)
    return getattr(risultato, nome, None)


def crea_server(
    chiave: str | None,
    registro: Registro,
    *,
    magazzino: Magazzino | None = None,
    limite: Limite | None = None,
) -> MCPServer:
    persona = riconosci(chiave)
    nome = persona.nome if persona else None
    deposito = magazzino or Magazzino()
    freno = limite or Limite()
    in_domanda: set[tuple[str, str]] = set()  # conferme già contate, in attesa della risposta

    async def controllo(ctx, call_next):
        if ctx.method != "tools/call":
            return await call_next(ctx)

        parametri = ctx.params or {}
        strumento = str(parametri.get("name", ""))
        argomenti = parametri.get("arguments")
        argomenti = argomenti if isinstance(argomenti, dict) else {}

        # La conferma non dice su quale sistema agisce: lo dice l'anteprima conservata.
        if strumento == "conferma_rettifica":
            anteprima = deposito.in_attesa(argomenti.get("codice_conferma"), nome) if nome else None
            sistema = anteprima.sistema if anteprima else None
        else:
            sistema = argomenti.get("sistema")

        voce = dict(
            persona=nome,
            ruolo=persona.ruolo if persona else None,
            strumento=strumento,
            sistema=sistema,
        )

        # Con le versioni recenti del protocollo la risposta della persona torna con un secondo messaggio.
        # È la stessa richiesta: non si conta due volte. Il campo lo scrive il client, quindi vale solo
        # per una conferma che il server ha davvero lasciato in sospeso, e una volta sola.
        attesa = (nome, str(argomenti.get("codice_conferma"))) if strumento == "conferma_rettifica" else None
        gia_contata = bool(parametri.get("inputResponses")) and attesa in in_domanda
        if gia_contata:
            in_domanda.discard(attesa)

        if not gia_contata and not freno.consenti(nome):
            motivo = "troppe richieste, riprova più tardi"
        else:
            decisione = decidi(persona, strumento, sistema)
            motivo = None if decisione.permesso else decisione.motivo
            if strumento == "conferma_rettifica" and motivo == "sistema sconosciuto":
                motivo = "codice di conferma non valido, scaduto o già usato"

        # Prima si scrive, poi si esegue: se il registro non è scrivibile, non succede niente.
        ammesso = "risposta della persona" if parametri.get("inputResponses") else "consentito"
        registro.annota(**voce, esito="negato" if motivo else "permesso", motivo=motivo or ammesso)
        if motivo:
            return CallToolResult(
                content=[TextContent(type="text", text=f"Richiesta negata: {motivo}.")],
                is_error=True,
            )

        try:
            risultato = await call_next(ctx)
        except Exception:
            registro.annota(**voce, esito="fallito", motivo="errore durante l'esecuzione")
            raise
        if _campo(risultato, "is_error", "isError"):
            registro.annota(**voce, esito="fallito", motivo="lo strumento ha risposto con un errore")
        if attesa and not parametri.get("inputResponses") and _campo(risultato, "result_type", "resultType") == "input_required":
            in_domanda.add(attesa)
        return risultato

    server = MCPServer("magazzino-con-permessi", middleware=[controllo])

    def trova(sistema: str, codice: str) -> dict:
        try:
            return deposito.articolo(sistema, codice)
        except LookupError as errore:
            raise ToolError(str(errore)) from None

    @server.tool(annotations=SOLA_LETTURA)
    def cerca_articoli(sistema: str, testo: str = "") -> list[dict]:
        """Cerca articoli per codice o descrizione (sistema: sviluppo, collaudo, produzione)."""
        return deposito.cerca(sistema, testo)

    @server.tool(annotations=SOLA_LETTURA)
    def leggi_articolo(sistema: str, codice: str) -> dict:
        """Legge descrizione e giacenza di un articolo."""
        return trova(sistema, codice)

    @server.tool(annotations=SOLA_LETTURA)
    def anteprima_rettifica(
        sistema: str,
        codice: str,
        nuova_giacenza: Annotated[int, Field(strict=True, ge=0, le=100_000)],
        motivo: Annotated[str, Field(min_length=3, max_length=200)],
    ) -> dict:
        """Mostra cosa cambierebbe, SENZA modificare niente. Restituisce il codice di conferma."""
        trova(sistema, codice)
        codice_conferma, anteprima = deposito.prepara(nome, sistema, codice, nuova_giacenza, motivo)
        return {"riepilogo": anteprima.riepilogo(), "codice_conferma": codice_conferma}

    async def chiedi_alla_persona(codice_conferma: str) -> Conferma | Elicit[Conferma]:
        """La domanda va alla persona attraverso il client: l'assistente non può rispondere al posto suo."""
        anteprima = deposito.in_attesa(codice_conferma, nome)
        if anteprima is None:
            return Conferma(confermo=False)
        return Elicit(f"Confermi la modifica? {anteprima.riepilogo()}", Conferma)

    @server.tool(annotations=ToolAnnotations(destructive_hint=True))
    def conferma_rettifica(
        codice_conferma: str,
        risposta: Annotated[ElicitationResult[Conferma], Resolve(chiedi_alla_persona)],
    ) -> str:
        """Applica una modifica già vista in anteprima, dopo il sì della persona."""
        anteprima = deposito.in_attesa(codice_conferma, nome)
        if anteprima is None:
            raise ToolError("Codice di conferma non valido, scaduto o già usato.")
        voce = dict(persona=nome, ruolo=persona.ruolo, strumento="conferma_rettifica", sistema=anteprima.sistema)

        if not (isinstance(risposta, AcceptedElicitation) and risposta.data.confermo):
            deposito.scarta(codice_conferma)
            registro.annota(**voce, esito="annullato", motivo="la persona non ha confermato")
            return "Annullato: non è stato modificato niente."
        try:
            registro.annota(**voce, esito="confermato", motivo=f"{anteprima.codice}: {anteprima.prima} -> {anteprima.dopo}")
            deposito.applica(codice_conferma, nome)
        except LookupError as errore:
            raise ToolError(str(errore)) from None
        return f"Fatto. {anteprima.riepilogo()}"

    @server.tool(annotations=SOLA_LETTURA)
    def leggi_registro(ultime: Annotated[int, Field(ge=1, le=100)] = 20) -> list[dict]:
        """Le ultime righe del registro (solo responsabile)."""
        return registro.righe()[-ultime:]

    return server


def main() -> None:
    registro = Registro(os.environ.get("MCP_REGISTRO", "registro.jsonl"))
    crea_server(os.environ.get("MCP_CHIAVE"), registro).run()


if __name__ == "__main__":
    main()

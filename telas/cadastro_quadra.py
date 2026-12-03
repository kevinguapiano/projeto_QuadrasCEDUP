"""Cadastro de uma nova quadra pelo gestor."""

import asyncio

from database import inserir_quadra
from telas.formulario_quadra import FormularioQuadra, criar_botao_salvar
from ui.componentes import tratar_erro


def construir_tela_cadastro(ctx):
    page = ctx.page
    formulario = FormularioQuadra(ctx)
    botao_salvar = criar_botao_salvar("Salvar quadra")

    async def salvar_nova_quadra(e):
        try:
            dados = formulario.ler_dados()
        except ValueError as erro:
            tratar_erro(ctx, erro, "", formulario.erro)
            return
        # Agenda padrão; o gestor ajusta horários e duração na tela de agenda.
        dados.update({"abertura": "08:00", "fechamento": "00:00", "duracao_slot": 60})

        botao_salvar.disabled = True
        formulario.ocupado(True)
        page.update()
        try:
            await asyncio.to_thread(inserir_quadra, dados, ctx.sessao_usuario["id"])
        except Exception as erro:
            botao_salvar.disabled = False
            formulario.ocupado(False)
            tratar_erro(ctx, erro, "Não foi possível salvar a quadra. Tente novamente.", formulario.erro)
            return
        ctx.avisar("Quadra cadastrada. Ajuste os horários em \"Agenda\" se precisar.")
        ctx.navegar("/gestor")

    botao_salvar.on_click = salvar_nova_quadra
    return formulario.construir_view(
        ctx, "/cadastrar", "Cadastrar quadra",
        "Preencha as informações que os jogadores verão.", botao_salvar,
    )

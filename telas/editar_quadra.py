"""Edição do perfil de uma quadra do gestor logado."""

import asyncio

import flet as ft

from database import atualizar_quadra as atualizar_quadra_db, obter_quadra
from telas.formulario_quadra import FormularioQuadra, criar_botao_salvar
from ui.componentes import tratar_erro
from ui.tema import FUNDO, VERMELHO_SUAVE


def construir_tela_editar_quadra(ctx, quadra_id):
    page = ctx.page
    quadra = obter_quadra(quadra_id)
    if quadra is None or quadra["owner_id"] != ctx.sessao_usuario["id"]:
        return ft.View(
            [ft.AppBar(), ft.Text("Você não tem permissão para editar esta quadra.", color=VERMELHO_SUAVE)],
            route=f"/editar-quadra/{quadra_id}",
            bgcolor=FUNDO,
        )

    formulario = FormularioQuadra(ctx, quadra)
    botao_salvar = criar_botao_salvar("Salvar perfil")

    async def salvar(e):
        try:
            dados = formulario.ler_dados()
        except ValueError as erro:
            tratar_erro(ctx, erro, "", formulario.erro)
            return
        botao_salvar.disabled = True
        formulario.ocupado(True)
        page.update()
        try:
            atualizado = await asyncio.to_thread(
                atualizar_quadra_db, quadra_id, ctx.sessao_usuario["id"], dados
            )
        except Exception as erro:
            atualizado, falha = False, erro
        else:
            falha = None
        if not atualizado:
            botao_salvar.disabled = False
            formulario.ocupado(False)
            tratar_erro(
                ctx, falha or ValueError("A quadra não pertence a esta conta."),
                "Não foi possível salvar as alterações.", formulario.erro,
            )
            return
        ctx.avisar("Perfil da quadra atualizado.")
        ctx.navegar("/gestor")

    botao_salvar.on_click = salvar
    return formulario.construir_view(
        ctx, f"/editar-quadra/{quadra_id}", "Editar perfil da quadra",
        "Atualize como sua quadra aparece para os jogadores.", botao_salvar,
    )

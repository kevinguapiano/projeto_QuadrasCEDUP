"""Tela de login e cadastro de jogadores e gestores."""

import asyncio
import sqlite3

import flet as ft

from database import autenticar_usuario, criar_usuario
from ui.componentes import botao_principal, campo_formulario, tratar_erro
from ui.tema import (
    BORDA,
    ESPACAMENTO_1,
    ESPACAMENTO_2,
    ESPACAMENTO_4,
    FUNDO,
    LARANJA,
    RAIO_CHIP,
    RAIO_CONTROLE,
    SUPERFICIE,
    SUPERFICIE_ELEVADA,
    TAMANHO_LEGENDA,
    TAMANHO_TEXTO,
    TAMANHO_TITULO_TELA,
    TEXTO,
    TEXTO_SUAVE,
    VERMELHO_SUAVE,
)


def construir_tela_login(ctx):
    page = ctx.page
    input_usuario = ft.TextField(
        label="Usuário", border_radius=RAIO_CONTROLE, prefix_icon=ft.Icons.PERSON,
        bgcolor=SUPERFICIE_ELEVADA, border_color=BORDA, focused_border_color=LARANJA,
    )
    input_senha = ft.TextField(
        label="Senha", password=True, can_reveal_password=True,
        border_radius=RAIO_CONTROLE, prefix_icon=ft.Icons.LOCK, bgcolor=SUPERFICIE_ELEVADA,
        border_color=BORDA, focused_border_color=LARANJA,
    )
    txt_erro = ft.Text("", color=VERMELHO_SUAVE, size=TAMANHO_LEGENDA, text_align=ft.TextAlign.CENTER)

    def entrar(usuario):
        ctx.sessao_usuario.update(usuario)
        destino = ctx.rota_apos_login()
        if destino == page.route:
            ctx.reconstruir_rota()  # já está na rota do convite: só monta a tela agora logado
        else:
            ctx.navegar(destino)

    def autenticar(e):
        # A senha é comparada exatamente como foi digitada (o cadastro também não a altera).
        try:
            usuario = autenticar_usuario(input_usuario.value or "", input_senha.value or "")
        except sqlite3.Error:
            txt_erro.value = "Não foi possível verificar seus dados. Tente novamente."
            page.update()
            return
        if usuario is None:
            txt_erro.value = "Usuário ou senha incorretos."
            page.update()
            return
        txt_erro.value = ""
        entrar(usuario)

    input_usuario.on_submit = lambda e: input_senha.focus()
    input_senha.on_submit = autenticar

    def abrir_cadastro(tipo):
        campo_nome = campo_formulario("Seu nome", autofocus=True)
        campo_telefone = campo_formulario(
            "Telefone com DDD (opcional)", keyboard_type=ft.KeyboardType.PHONE
        )
        campo_novo_usuario = campo_formulario("Nome de usuário (mínimo 3 caracteres)")
        campo_nova_senha = campo_formulario(
            "Senha (mínimo 8 caracteres)", password=True, can_reveal_password=True
        )
        erro_cadastro = ft.Text(color=VERMELHO_SUAVE, size=TAMANHO_LEGENDA)
        progresso_cadastro = ft.ProgressRing(visible=False, width=18, height=18, color=LARANJA, stroke_width=2)
        botao_cadastrar = botao_principal("Criar conta", None, largura=150)

        async def cadastrar(e):
            botao_cadastrar.disabled = True
            progresso_cadastro.visible = True
            page.update()
            try:
                usuario = await asyncio.to_thread(
                    criar_usuario,
                    campo_novo_usuario.value or "",
                    campo_nova_senha.value or "",
                    tipo=tipo,
                    nome_exibicao=campo_nome.value or "",
                    telefone=campo_telefone.value or "",
                )
            except Exception as erro:
                botao_cadastrar.disabled = False
                progresso_cadastro.visible = False
                tratar_erro(ctx, erro, "Não foi possível criar a conta. Tente novamente.", erro_cadastro)
                return
            ctx.fechar_dialogo()
            entrar(usuario)

        botao_cadastrar.on_click = cadastrar

        ctx.abrir_dialogo(
            ft.AlertDialog(
                modal=True,
                title=ft.Text(f"Criar conta de {tipo}", color=TEXTO),
                content=ft.Column(
                    [campo_nome, campo_telefone, campo_novo_usuario, campo_nova_senha, erro_cadastro, progresso_cadastro],
                    tight=True,
                    width=min(380, max(240, (page.width or 412) - 32)),
                    scroll=ft.ScrollMode.AUTO,
                ),
                actions=[
                    ft.OutlinedButton("Cancelar", height=48, on_click=lambda e: ctx.fechar_dialogo()),
                    botao_cadastrar,
                ],
            )
        )

    card_login = ft.Container(
        width=min(440, max(260, (page.width or 472) - 32)),
        padding=ESPACAMENTO_4,
        bgcolor=SUPERFICIE,
        border_radius=RAIO_CHIP,
        border=ft.Border.all(1, BORDA),
        shadow=ft.BoxShadow(blur_radius=24, color="#55000000", offset=ft.Offset(0, 8)),
        content=ft.Column([
            ft.Icon(ft.Icons.SPORTS_SOCCER, size=52, color=LARANJA),
            ft.Text("Quadra Search", size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
            ft.Text("Encontre e reserve sua próxima partida", color=TEXTO_SUAVE, size=TAMANHO_TEXTO),
            ft.Container(height=ESPACAMENTO_1),
            *(
                [ft.Container(
                    ft.Row([
                        ft.Icon(ft.Icons.GROUPS, color=LARANJA),
                        ft.Text("Você foi chamado para um racha! Entre ou crie sua conta de jogador para participar.",
                                color=TEXTO, size=TAMANHO_LEGENDA, expand=True),
                    ]),
                    padding=ESPACAMENTO_2, border=ft.Border.all(1, LARANJA), border_radius=RAIO_CONTROLE,
                )]
                if ctx.rota_pendente else []
            ),
            input_usuario,
            input_senha,
            txt_erro,
            botao_principal("Entrar", autenticar, ft.Icons.LOGIN, largura=220),
            ft.TextButton("Criar conta de jogador", height=48, on_click=lambda e: abrir_cadastro("jogador")),
            ft.TextButton("Sou gestor: criar minha conta", height=48, on_click=lambda e: abrir_cadastro("gestor")),
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=ESPACAMENTO_2, tight=True)
    )

    # A tela rola: em janelas baixas os botões de cadastro não podem ficar escondidos.
    return ft.View(
        [card_login],
        route="/",
        padding=16,
        bgcolor=FUNDO,
        scroll=ft.ScrollMode.AUTO,
        vertical_alignment=ft.MainAxisAlignment.CENTER,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )

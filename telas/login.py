"""Telas da aplicação Quadra Search."""

from ui.tema import ESPACAMENTO_1, ESPACAMENTO_2, ESPACAMENTO_3, ESPACAMENTO_4
from ui.tema import TAMANHO_TITULO_TELA, TAMANHO_TITULO_CARTAO, TAMANHO_TEXTO, TAMANHO_LEGENDA
from ui.tema import RAIO_CARTAO, RAIO_CONTROLE, RAIO_CHIP

import asyncio
import math
import sqlite3
import urllib.parse
from datetime import datetime

import flet as ft

from database import (
    autenticar_usuario,
    criar_usuario,
)

from ui.componentes import (
    botao_principal,
    campo_formulario,
)

from ui.tema import (
    BORDA,
    FUNDO,
    LARANJA,
    SUPERFICIE,
    SUPERFICIE_ELEVADA,
    TEXTO,
    TEXTO_SUAVE,
    VERMELHO_SUAVE,
)

def construir_tela_login(ctx):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    estado_busca = ctx.estado_busca
    dialogo_reserva_aberto = ctx.dialogo_reserva_aberto
    botao_notificacao_atual = ctx.botao_notificacao_atual
    reserva_rapida = ctx.reserva_rapida
    navegar = ctx.navegar
    acoes_appbar = ctx.acoes_appbar
    # Campos de entrada de dados para credenciais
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

    # Validação do login de acordo com o perfil
    def autenticar(e):
        usr = (input_usuario.value or "").strip().lower()
        pwd = (input_senha.value or "").strip()
        try:
            usuario = autenticar_usuario(usr, pwd)
        except sqlite3.Error:
            txt_erro.value = "Não foi possível verificar seus dados. Tente novamente."
            page.update()
            return
        if usuario is None:
            txt_erro.value = "Login incorreto! Tente novamente."
            page.update()
            return
        sessao_usuario.update(usuario)
        txt_erro.value = ""
        navegar("/gestor" if usuario["tipo"] == "gestor" else "/home")

    input_senha.on_submit = autenticar

    def abrir_cadastro(tipo):
        nome_tela = "jogador" if tipo == "jogador" else "gestor"
        campo_nome = campo_formulario("Seu nome", autofocus=True)
        campo_telefone = campo_formulario("Telefone para contato (opcional)", keyboard_type=ft.KeyboardType.PHONE)
        campo_novo_usuario = campo_formulario("Nome de usuário")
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
            except ValueError as erro:
                botao_cadastrar.disabled = False
                progresso_cadastro.visible = False
                erro_cadastro.value = "Confira os dados informados e tente novamente."
                page.update()
                return
            except sqlite3.Error:
                botao_cadastrar.disabled = False
                progresso_cadastro.visible = False
                erro_cadastro.value = "Não foi possível criar a conta. Tente novamente."
                page.update()
                return
            except Exception:
                botao_cadastrar.disabled = False
                progresso_cadastro.visible = False
                erro_cadastro.value = "O cadastro não foi concluído. Confira os dados e tente novamente."
                page.update()
                return
            page.pop_dialog()
            sessao_usuario.update(usuario)
            navegar("/gestor" if tipo == "gestor" else "/home")

        botao_cadastrar.on_click = cadastrar

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text(f"Criar conta de {nome_tela}", color=TEXTO),
                content=ft.Column(
                    [campo_nome, campo_telefone, campo_novo_usuario, campo_nova_senha, erro_cadastro, progresso_cadastro],
                    tight=True,
                    width=min(380, max(240, (page.width or 412) - 32)),
                    scroll=ft.ScrollMode.AUTO,
                ),
                actions=[
                    ft.OutlinedButton("Cancelar", height=48, on_click=lambda e: page.pop_dialog()),
                    botao_cadastrar,
                ],
            )
        )

    # Cartão centralizado contendo o formulário de login
    card_login = ft.Container(
        width=min(440, max(260, (page.width or 472) - 32)),
        max_width=440,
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
            input_usuario,
            input_senha,
            txt_erro,
            botao_principal("Entrar", autenticar, ft.Icons.LOGIN, largura=220),
            ft.TextButton("Criar conta de jogador", height=48, on_click=lambda e: abrir_cadastro("jogador")),
            ft.TextButton("Sou gestor: criar minha conta", height=48, on_click=lambda e: abrir_cadastro("gestor")),
        ], horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=ESPACAMENTO_2)
    )

    return ft.View(
        [
            ft.Container(
                content=card_login,
                alignment=ft.Alignment(0, 0),
                expand=True
            )
        ],
        route="/",
        padding=16,
        bgcolor=FUNDO,
    )

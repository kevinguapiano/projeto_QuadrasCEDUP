"""Proteção de acesso e montagem da pilha de telas por rota."""

import asyncio
import sqlite3

import flet as ft

from telas.agenda import construir_tela_agenda
from telas.cadastro_quadra import construir_tela_cadastro
from telas.detalhes import construir_tela_detalhes
from telas.editar_quadra import construir_tela_editar_quadra
from telas.gestor import construir_tela_gestor
from telas.home import construir_tela_home
from telas.login import construir_tela_login
from telas.minhas_reservas import construir_tela_minhas_reservas
from telas.notificacoes import construir_tela_notificacoes
from ui.tema import FUNDO, LARANJA, TEXTO, TEXTO_SUAVE


def mudar_rota(ctx, e=None):
    page = ctx.page
    if ctx.sessao_usuario["tipo"] is None:
        _montar_rota(ctx)
        return

    ctx.geracao_carregamento += 1
    geracao = ctx.geracao_carregamento
    rota_solicitada = page.route or "/"
    page.views.clear()
    page.views.append(
        ft.View(
            [
                ft.Container(
                    content=ft.Column(
                        [
                            ft.ProgressRing(color=LARANJA, width=40, height=40),
                            ft.Text("Carregando…", color=TEXTO_SUAVE, size=14),
                        ],
                        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                        spacing=16,
                    ),
                    alignment=ft.Alignment(0, 0),
                    expand=True,
                )
            ],
            route=rota_solicitada,
            bgcolor=FUNDO,
        )
    )
    page.update()
    page.run_task(_montar_rota_apos_loading, ctx, geracao, rota_solicitada)


async def _montar_rota_apos_loading(ctx, geracao, rota_solicitada):
    await asyncio.sleep(0.05)
    if geracao != ctx.geracao_carregamento or rota_solicitada != (ctx.page.route or "/"):
        return
    try:
        _montar_rota(ctx)
    except sqlite3.Error:
        page = ctx.page
        page.views.clear()
        page.views.append(
            ft.View(
                [
                    ft.Container(
                        content=ft.Column(
                            [
                                ft.Icon(ft.Icons.CLOUD_OFF, color=TEXTO_SUAVE, size=40),
                                ft.Text("Não foi possível carregar esta tela", color=TEXTO, size=18, weight="bold"),
                                ft.Text("Verifique sua conexão local e tente novamente.", color=TEXTO_SUAVE, size=14),
                                ft.OutlinedButton("Tentar novamente", on_click=lambda e: mudar_rota(ctx), height=48),
                            ],
                            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=8,
                        ),
                        alignment=ft.Alignment(0, 0),
                        expand=True,
                    )
                ],
                route=ctx.page.route,
                bgcolor=FUNDO,
            )
        )
        page.update()


def _montar_rota(ctx):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    page.views.clear()

    # Proteção de rotas: se não houver login efetuado, força exibição do Login.
    if sessao_usuario["tipo"] is None:
        page.views.append(construir_tela_login(ctx))
        page.update()
        return

    # IDs inválidos ou rotas desconhecidas retornam para uma tela segura.
    if page.route.startswith("/quadra/"):
        try:
            int(page.route.rsplit("/", 1)[1])
        except (ValueError, IndexError):
            page.route = "/home"
    if page.route.startswith("/agenda/"):
        try:
            int(page.route.rsplit("/", 1)[1])
        except (ValueError, IndexError):
            page.route = "/gestor"
    if page.route.startswith("/editar-quadra/"):
        try:
            int(page.route.rsplit("/", 1)[1])
        except (ValueError, IndexError):
            page.route = "/gestor"

    if sessao_usuario["tipo"] == "gestor":
        rota_permitida = (
            page.route in ("/", "/gestor", "/cadastrar", "/home", "/notificacoes")
            or page.route.startswith(("/quadra/", "/agenda/", "/editar-quadra/"))
        )
        if not rota_permitida:
            page.route = "/gestor"
    elif sessao_usuario["tipo"] == "jogador":
        rota_permitida = (
            page.route in ("/", "/home", "/minhas-reservas", "/notificacoes")
            or page.route.startswith("/quadra/")
        )
        if not rota_permitida:
            page.route = "/home"

    # Pilha de telas para o perfil gestor.
    if sessao_usuario["tipo"] == "gestor":
        page.views.append(construir_tela_gestor(ctx))
        if page.route == "/cadastrar":
            page.views.append(construir_tela_cadastro(ctx))
        elif page.route == "/home":
            page.views.append(construir_tela_home(ctx))
        elif page.route == "/notificacoes":
            page.views.append(construir_tela_notificacoes(ctx))
        elif page.route.startswith("/agenda/"):
            agenda_id = int(page.route.rsplit("/", 1)[1])
            page.views.append(construir_tela_agenda(ctx, agenda_id))
        elif page.route.startswith("/editar-quadra/"):
            quadra_id = int(page.route.rsplit("/", 1)[1])
            page.views.append(construir_tela_editar_quadra(ctx, quadra_id))
        elif page.route.startswith("/quadra/"):
            quadra_id = int(page.route.rsplit("/", 1)[1])
            page.views.append(construir_tela_detalhes(ctx, quadra_id))

    # Pilha de telas para o perfil jogador.
    elif sessao_usuario["tipo"] == "jogador":
        page.views.append(construir_tela_home(ctx))
        if page.route == "/minhas-reservas":
            page.views.append(construir_tela_minhas_reservas(ctx))
        elif page.route == "/notificacoes":
            page.views.append(construir_tela_notificacoes(ctx))
        elif page.route.startswith("/quadra/"):
            quadra_id = int(page.route.rsplit("/", 1)[1])
            page.views.append(construir_tela_detalhes(ctx, quadra_id))

    page.update()


def voltar_tela(ctx, e=None):
    page = ctx.page
    if len(page.views) <= 1:
        return
    page.views.pop()
    rota_anterior = page.views[-1].route
    ctx.navegar(rota_anterior)

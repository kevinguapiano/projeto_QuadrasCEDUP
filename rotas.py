"""Proteção de acesso e montagem da pilha de telas por rota."""

import asyncio
import re
import time
import sqlite3

import flet as ft

from telas.agenda import construir_tela_agenda
from telas.cadastro_quadra import construir_tela_cadastro
from telas.dashboard import construir_tela_dashboard
from telas.detalhes import construir_tela_detalhes
from telas.editar_quadra import construir_tela_editar_quadra
from telas.gestor import construir_tela_gestor
from telas.home import construir_tela_home
from telas.login import construir_tela_login
from telas.minhas_reservas import construir_tela_minhas_reservas
from telas.notificacoes import construir_tela_notificacoes
from telas.perfil import construir_tela_perfil
from telas.racha import construir_tela_racha
from ui.tema import FUNDO, LARANJA, TEXTO, TEXTO_SUAVE

# Para cada perfil: tela-base da pilha, rotas fixas e rotas com ID numérico no final.
PERFIS = {
    "gestor": {
        "base": construir_tela_gestor,
        "rota_base": "/gestor",
        "fixas": {
            "/cadastrar": construir_tela_cadastro,
            "/dashboard": construir_tela_dashboard,
            "/home": construir_tela_home,
            "/notificacoes": construir_tela_notificacoes,
        },
        "com_id": {
            "/agenda/": construir_tela_agenda,
            "/editar-quadra/": construir_tela_editar_quadra,
            "/quadra/": construir_tela_detalhes,
        },
    },
    "jogador": {
        "base": construir_tela_home,
        "rota_base": "/home",
        "fixas": {
            "/minhas-reservas": construir_tela_minhas_reservas,
            "/notificacoes": construir_tela_notificacoes,
            "/perfil": construir_tela_perfil,
        },
        "com_id": {"/quadra/": construir_tela_detalhes},
        "com_codigo": {"/racha/": construir_tela_racha},
    },
}
CODIGO_VALIDO = re.compile(r"[A-Za-z0-9_-]{4,32}")


def _tela_centralizada(controles, rota):
    return ft.View(
        [
            ft.Container(
                content=ft.Column(
                    controles, horizontal_alignment=ft.CrossAxisAlignment.CENTER, spacing=12
                ),
                alignment=ft.Alignment(0, 0),
                expand=True,
            )
        ],
        route=rota,
        bgcolor=FUNDO,
    )


def mudar_rota(ctx, e=None):
    page = ctx.page
    if ctx.sessao_usuario["tipo"] is None:
        _montar_rota(ctx)
        return

    espera = ctx.fechando_dialogo_ate - time.monotonic()
    if espera > 0:
        # Só troca a View depois que o diálogo terminar de fechar.
        async def depois():
            await asyncio.sleep(espera)
            mudar_rota(ctx, e)

        page.run_task(depois)
        return

    ctx.geracao_carregamento += 1
    geracao = ctx.geracao_carregamento
    rota_solicitada = page.route or "/"
    page.views.clear()
    page.views.append(
        _tela_centralizada(
            [
                ft.ProgressRing(color=LARANJA, width=40, height=40),
                ft.Text("Carregando…", color=TEXTO_SUAVE, size=14),
            ],
            rota_solicitada,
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
            _tela_centralizada(
                [
                    ft.Icon(ft.Icons.CLOUD_OFF, color=TEXTO_SUAVE, size=40),
                    ft.Text("Não foi possível carregar esta tela", color=TEXTO, size=18, weight="bold"),
                    ft.Text("Verifique o banco de dados local e tente novamente.", color=TEXTO_SUAVE, size=14),
                    ft.OutlinedButton("Tentar novamente", on_click=lambda e: mudar_rota(ctx), height=48),
                ],
                ctx.page.route,
            )
        )
        page.update()


def _resolver_rota(perfil, rota):
    """Devolve (construtor, id) da tela pedida ou (None, None) para a rota-base."""
    if rota in perfil["fixas"]:
        return perfil["fixas"][rota], None
    for prefixo, construtor in perfil["com_id"].items():
        if rota.startswith(prefixo):
            sufixo = rota[len(prefixo):]
            if sufixo.isdigit():
                return construtor, int(sufixo)
    for prefixo, construtor in perfil.get("com_codigo", {}).items():
        if rota.startswith(prefixo) and CODIGO_VALIDO.fullmatch(rota[len(prefixo):]):
            return construtor, rota[len(prefixo):]
    return None, None


def _montar_rota(ctx):
    page = ctx.page
    page.views.clear()

    # Sem login efetuado, qualquer rota mostra o Login.
    perfil = PERFIS.get(ctx.sessao_usuario["tipo"])
    if perfil is None:
        if (page.route or "").startswith("/racha/"):
            # Link de convite aberto sem login: depois de entrar, o jogador volta para ele.
            ctx.rota_pendente = page.route
        page.views.append(construir_tela_login(ctx))
        page.update()
        return

    construtor, item_id = _resolver_rota(perfil, page.route or "/")
    if construtor is None and page.route != perfil["rota_base"]:
        # Rotas desconhecidas ou com ID inválido voltam para a tela inicial do perfil.
        page.route = perfil["rota_base"]

    page.views.append(perfil["base"](ctx))
    if construtor is not None and construtor is not perfil["base"]:
        page.views.append(construtor(ctx) if item_id is None else construtor(ctx, item_id))
    page.update()


def voltar_tela(ctx, e=None):
    page = ctx.page
    if len(page.views) <= 1:
        return
    page.views.pop()
    ctx.navegar(page.views[-1].route)

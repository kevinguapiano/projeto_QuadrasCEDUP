"""Telas da aplicação Quadra Search."""

from ui.tema import ESPACAMENTO_1, ESPACAMENTO_2, ESPACAMENTO_3
from ui.tema import TAMANHO_TITULO_TELA, TAMANHO_TITULO_CARTAO, TAMANHO_TEXTO, TAMANHO_LEGENDA
from ui.tema import RAIO_CARTAO, RAIO_CONTROLE, RAIO_CHIP

import math
import sqlite3
import urllib.parse
from datetime import datetime

import flet as ft

from database import (
    listar_notificacoes,
    marcar_todas_notificacoes_lidas,
)

from ui.componentes import (
    cartao,
    estado_vazio,
)

from ui.tema import (
    FUNDO,
    TEXTO,
    TEXTO_SUAVE,
)

def construir_tela_notificacoes(ctx):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    estado_busca = ctx.estado_busca
    dialogo_reserva_aberto = ctx.dialogo_reserva_aberto
    botao_notificacao_atual = ctx.botao_notificacao_atual
    reserva_rapida = ctx.reserva_rapida
    navegar = ctx.navegar
    acoes_appbar = ctx.acoes_appbar
    notificacoes = listar_notificacoes(sessao_usuario["id"])
    marcar_todas_notificacoes_lidas(sessao_usuario["id"])
    controles = []
    for item in notificacoes:
        controles.append(
            cartao(
                ft.Row(
                    [
                        ft.Icon(
                            ft.Icons.CIRCLE if item["lida_em"] is None else ft.Icons.CIRCLE_OUTLINED,
                            color=TEXTO if item["lida_em"] is None else TEXTO_SUAVE,
                            size=12,
                        ),
                        ft.Column(
                            [
                                ft.Text(item["titulo"], weight="bold", color=TEXTO),
                                ft.Text(item["mensagem"], color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                                ft.Text(item["criada_em"], color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                            ],
                            spacing=ESPACAMENTO_1,
                            expand=True,
                        ),
                        ft.TextButton(
                            "Abrir",
                            height=48,
                            on_click=lambda e, rota=item["rota"]: navegar(rota) if rota else None,
                        ),
                    ],
                    spacing=ESPACAMENTO_2,
                    run_spacing=ESPACAMENTO_1,
                    wrap=True,
                ),
                padding=ESPACAMENTO_2,
            )
        )
    if not controles:
        controles.append(
            estado_vazio(
                ft.Icons.NOTIFICATIONS_NONE,
                "Você está em dia",
                "Quando houver atualizações, elas aparecerão aqui.",
                "Voltar ao app",
                lambda e: navegar("/home" if sessao_usuario["tipo"] == "jogador" else "/gestor"),
            )
        )
    return ft.View(
        [
            ft.AppBar(
                title=ft.Text("Notificações"),
                bgcolor=ft.Colors.TRANSPARENT,
                actions=acoes_appbar(),
            ),
            ft.Container(
                max_width=900,
                content=ft.Column(
                    [
                        ft.Text("Atualizações da sua conta", size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
                        ft.Text("Pedidos, confirmações e cancelamentos ficam guardados aqui.", color=TEXTO_SUAVE),
                        *controles,
                    ],
                    spacing=ESPACAMENTO_2,
                ),
            ),
        ],
        route="/notificacoes",
        scroll=ft.ScrollMode.AUTO,
        padding=24,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )

"""Lista de notificações da conta; abrir a tela marca todas como lidas."""

import flet as ft

from database import listar_notificacoes, marcar_todas_notificacoes_lidas
from ui.componentes import cartao, estado_vazio, exibir_data_hora
from ui.tema import ESPACAMENTO_1, ESPACAMENTO_2, FUNDO, TAMANHO_LEGENDA, TAMANHO_TITULO_TELA, TEXTO, TEXTO_SUAVE


def construir_tela_notificacoes(ctx):
    sessao_usuario = ctx.sessao_usuario
    navegar = ctx.navegar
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
                                ft.Text(exibir_data_hora(item["criada_em"]), color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                            ],
                            spacing=ESPACAMENTO_1,
                            expand=True,
                        ),
                        ft.TextButton(
                            "Abrir",
                            height=48,
                            on_click=lambda e, rota=item["rota"]: navegar(rota),
                            visible=bool(item["rota"]),
                        ),
                    ],
                    spacing=ESPACAMENTO_2,
                    run_spacing=ESPACAMENTO_1,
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
                lambda e: navegar(ctx.rota_inicial()),
            )
        )
    return ft.View(
        [
            ft.AppBar(
                title=ft.Text("Notificações"),
                bgcolor=ft.Colors.TRANSPARENT,
                actions=ctx.acoes_appbar(),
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

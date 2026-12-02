"""Telas da aplicação Quadra Search."""

from ui.tema import ESPACAMENTO_1, ESPACAMENTO_2, ESPACAMENTO_3
from ui.tema import TAMANHO_TITULO_TELA, TAMANHO_TITULO_CARTAO, TAMANHO_TEXTO, TAMANHO_LEGENDA
from ui.tema import RAIO_CARTAO, RAIO_CONTROLE, RAIO_CHIP

import math
import sqlite3
import sqlite3
import urllib.parse
from datetime import datetime

import flet as ft

from database import (
    listar_reservas_pendentes,
    listar_proximos_jogos,
    responder_reserva,
    resumo_gestor,
)

from ui.componentes import (
    botao_principal,
    cartao,
    formatar_preco,
    exibir_data,
    estado_vazio,
)

from ui.tema import (
    AMBAR,
    FUNDO,
    LARANJA,
    TEXTO,
    TEXTO_ESCURO,
    TEXTO_SUAVE,
    VERDE,
    SUPERFICIE_ELEVADA,
    VERMELHO_SUAVE,
)

def abrir_dialogo_reserva(ctx, reserva):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    estado_busca = ctx.estado_busca
    dialogo_reserva_aberto = ctx.dialogo_reserva_aberto
    botao_notificacao_atual = ctx.botao_notificacao_atual
    reserva_rapida = ctx.reserva_rapida
    navegar = ctx.navegar
    acoes_appbar = ctx.acoes_appbar
    if dialogo_reserva_aberto["id"] == reserva["id"]:
        return
    dialogo_reserva_aberto["id"] = reserva["id"]

    def decidir(aceitar):
        page.pop_dialog()
        dialogo_reserva_aberto["id"] = None
        try:
            sucesso = responder_reserva(
                reserva["id"], sessao_usuario["id"], aceitar
            )
        except sqlite3.Error:
            page.snack_bar = ft.SnackBar(ft.Text("Não foi possível atualizar a reserva. Tente novamente."))
            page.snack_bar.open = True
            ctx.reconstruir_rota(page.route)
            return
        if sucesso:
            for quadra in ctx.quadras:
                if quadra["id"] == reserva["quadra_id"]:
                    for dia in quadra["grade_horarios"]:
                        if dia["data"] == reserva["data"]:
                            for slot in dia["slots"]:
                                if slot["hora"] == reserva["hora"]:
                                    slot["livre"] = not aceitar
            resultado = "Reserva aprovada." if aceitar else "Reserva recusada; horário liberado."
            page.snack_bar = ft.SnackBar(ft.Text(resultado))
        else:
            page.snack_bar = ft.SnackBar(
                ft.Text("Esta solicitação já foi processada ou não pertence às suas quadras.")
            )
        page.snack_bar.open = True
        ctx.reconstruir_rota(page.route)

    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            title=ft.Text("Solicitação de reserva"),
            content=ft.Text(
                f"{reserva['jogador']} quer reservar {reserva['quadra']}\n"
                f"{exibir_data(reserva['data'])} às {reserva['hora']}\n"
                f"Duração: {reserva['duracao_minutos']} minutos\n"
                f"Total: {formatar_preco(reserva['valor_total'])}."
            ),
            actions=[
                ft.FilledButton(
                    "Recusar",
                    height=48,
                    on_click=lambda e: decidir(False),
                    bgcolor=VERMELHO_SUAVE,
                    color=TEXTO_ESCURO,
                ),
                botao_principal("Aceitar", lambda e: decidir(True), ft.Icons.CHECK, largura=150, cor=VERDE),
            ],
            on_dismiss=lambda e: dialogo_reserva_aberto.update({"id": None}),
        )
    )

def construir_tela_gestor(ctx):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    estado_busca = ctx.estado_busca
    dialogo_reserva_aberto = ctx.dialogo_reserva_aberto
    botao_notificacao_atual = ctx.botao_notificacao_atual
    reserva_rapida = ctx.reserva_rapida
    navegar = ctx.navegar
    acoes_appbar = ctx.acoes_appbar
    indicadores = resumo_gestor(sessao_usuario["id"])
    jogos_proximos = listar_proximos_jogos(sessao_usuario["id"])

    header_gestor = cartao(
        content=ft.Row([
            ft.Container(
                padding=ESPACAMENTO_1,
                bgcolor=SUPERFICIE_ELEVADA,
                border_radius=RAIO_CONTROLE,
                content=ft.Icon(ft.Icons.ADMIN_PANEL_SETTINGS, color=TEXTO_SUAVE, size=30)
            ),
            ft.Column([
                ft.Text(
                    f"Olá, {sessao_usuario.get('nome_exibicao', sessao_usuario['usuario'])}",
                    size=TAMANHO_TITULO_CARTAO, weight="bold",
                    color=TEXTO,
                ),
                ft.Text("Gerencie suas quadras e solicitações.", size=TAMANHO_LEGENDA, color=TEXTO_SUAVE)
            ], spacing=0)
        ], spacing=ESPACAMENTO_2),
        padding=16,
    )

    botoes_gestao = ft.Row(
        [
            botao_principal("Cadastrar quadra", lambda e: navegar("/cadastrar"), ft.Icons.ADD_BUSINESS),
            ft.OutlinedButton(
                "Explorar quadras",
                icon=ft.Icons.LIST_ALT,
                width=210,
                height=48,
                on_click=lambda e: navegar("/home"),
            ),
        ],
        spacing=ESPACAMENTO_2,
        run_spacing=ESPACAMENTO_2,
        wrap=True,
        alignment=ft.MainAxisAlignment.CENTER,
    )

    def cartao_indicador(titulo, valor, legenda, icone, cor):
        return ft.Container(
            width=215,
            content=cartao(
                ft.Column(
                    [
                        ft.Row(
                            [ft.Icon(icone, color=cor), ft.Text(titulo, color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, expand=True)],
                            spacing=ESPACAMENTO_1,
                        ),
                        ft.Text(valor, color=TEXTO, size=TAMANHO_TITULO_TELA, weight="bold"),
                        ft.Text(legenda, color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                    ],
                    spacing=ESPACAMENTO_1,
                ),
                padding=ESPACAMENTO_2,
            ),
        )

    taxa_ocupacao = f"{indicadores['taxa_ocupacao']:.1f}%".replace(".", ",")
    faturamento_mes = formatar_preco(indicadores["faturamento_estimado"])
    card_resumo = cartao(
        ft.Column(
            [
                ft.Text("Resumo do mês", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
                ft.Row(
                    [
                        cartao_indicador(
                            "Reservas do mês", str(indicadores["reservas_mes"]),
                            "todos os status", ft.Icons.EVENT_AVAILABLE, TEXTO_SUAVE,
                        ),
                        cartao_indicador(
                            "Faturamento estimado", faturamento_mes,
                            "reservas aceitas neste mês", ft.Icons.PAYMENTS, LARANJA,
                        ),
                        cartao_indicador(
                            "Taxa de ocupação", taxa_ocupacao,
                            f"últimos 30 dias · {indicadores['slots_reservados']}/{indicadores['slots_totais']} horários",
                            ft.Icons.CALENDAR_MONTH, TEXTO_SUAVE,
                        ),
                        cartao_indicador(
                            "Horário mais procurado", indicadores["horario_mais_procurado"],
                            "neste mês · pedidos pendentes e confirmados",
                            ft.Icons.SCHEDULE, TEXTO_SUAVE,
                        ),
                    ],
                    wrap=True,
                    spacing=ESPACAMENTO_2,
                    run_spacing=ESPACAMENTO_2,
                ),
            ],
            spacing=ESPACAMENTO_2,
        ),
        padding=ESPACAMENTO_2,
    )

    lista_jogos = ft.Column(spacing=ESPACAMENTO_2)
    if jogos_proximos:
        for jogo in jogos_proximos:
            telefone = "".join(caractere for caractere in (jogo["telefone"] or "") if caractere.isdigit())
            if telefone and not telefone.startswith("55"):
                telefone = "55" + telefone
            mensagem = (
                f"Olá {jogo['jogador']}! Sua reserva confirmada para {jogo['quadra']} "
                f"em {exibir_data(jogo['data'])} às {jogo['hora']}. Até lá!"
            )
            destino_whatsapp = f"https://wa.me/{telefone}" if telefone else "https://wa.me/"
            destino_whatsapp += f"?text={urllib.parse.quote(mensagem, safe='')}"
            lista_jogos.controls.append(
                cartao(
                    ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Text(
                                        f"{jogo['quadra']} · {exibir_data(jogo['data'])} às {jogo['hora']}",
                                        color=TEXTO,
                                        weight="bold",
                                    ),
                                    ft.Text(
                                        f"{jogo['jogador']} · {jogo['telefone'] or 'Telefone não informado'}",
                                        color=TEXTO_SUAVE,
                                        size=TAMANHO_LEGENDA,
                                    ),
                                ],
                                expand=True,
                                spacing=ESPACAMENTO_1,
                            ),
                            ft.TextButton("WhatsApp", icon=ft.Icons.CHAT, url=destino_whatsapp, height=48),
                        ],
                        wrap=True,
                        run_spacing=ESPACAMENTO_1,
                    ),
                    padding=ESPACAMENTO_2,
                )
            )
    else:
        lista_jogos.controls.append(
            estado_vazio(
                ft.Icons.SPORTS_SOCCER,
                "Sem jogos confirmados por enquanto",
                "Os próximos jogos de hoje e amanhã aparecerão nesta lista.",
            )
        )
    card_proximos = cartao(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Icon(ft.Icons.SPORTS_SOCCER, color=TEXTO_SUAVE),
                        ft.Text(f"Próximos jogos confirmados ({len(jogos_proximos)})", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
                    ],
                    spacing=ESPACAMENTO_2,
                ),
                lista_jogos,
            ],
            spacing=ESPACAMENTO_2,
        )
    )

    minhas_quadras = [
        quadra for quadra in ctx.quadras
        if quadra.get("owner_id") == sessao_usuario["id"]
    ]
    linhas_quadras = ft.Column(spacing=ESPACAMENTO_1)
    if minhas_quadras:
        for quadra in minhas_quadras:
            linhas_quadras.controls.append(
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(quadra["nome"], weight="bold", color=TEXTO),
                                ft.Text(
                                    f"{quadra['abertura']}–{quadra['fechamento']} · "
                                    f"blocos de {quadra['duracao_slot']} min",
                                    color=TEXTO_SUAVE,
                                    size=TAMANHO_LEGENDA,
                                ),
                            ],
                            expand=True,
                            spacing=ESPACAMENTO_1,
                        ),
                        ft.Row(
                            [
                                ft.OutlinedButton(
                                    "Editar perfil",
                                    icon=ft.Icons.EDIT_OUTLINED,
                                    height=48,
                                    on_click=lambda e, q_id=quadra["id"]: navegar(f"/editar-quadra/{q_id}"),
                                ),
                                ft.OutlinedButton(
                                    "Agenda",
                                    icon=ft.Icons.SCHEDULE,
                                    height=48,
                                    on_click=lambda e, q_id=quadra["id"]: navegar(f"/agenda/{q_id}"),
                                ),
                            ],
                            wrap=True,
                            spacing=ESPACAMENTO_1,
                        ),
                    ],
                    wrap=True,
                    run_spacing=ESPACAMENTO_1,
                )
            )
    else:
        linhas_quadras.controls.append(
                estado_vazio(
                    ft.Icons.STADIUM,
                    "Você ainda não cadastrou quadras",
                    "Cadastre uma quadra para configurar horários e receber reservas.",
                    "Cadastrar quadra",
                    lambda e: navegar("/cadastrar"),
                )
        )
    card_minhas_quadras = cartao(
        ft.Column(
            [
                ft.Text("Minhas quadras", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
                linhas_quadras,
            ],
            spacing=ESPACAMENTO_2,
        )
    )

    reservas_pendentes = listar_reservas_pendentes(sessao_usuario["id"])
    lista_reservas = ft.Column(spacing=ESPACAMENTO_2)
    if reservas_pendentes:
        for reserva in reservas_pendentes:
            lista_reservas.controls.append(
                cartao(
                    padding=ESPACAMENTO_2,
                    content=ft.Row(
                        [
                            ft.Column(
                                [
                                    ft.Row(
                                        [
                                            ft.Icon(ft.Icons.CIRCLE, color=AMBAR, size=11),
                                            ft.Text(reserva["quadra"], weight="bold", color=TEXTO),
                                        ],
                                        spacing=ESPACAMENTO_1,
                                    ),
                                    ft.Text(
                                        f"{reserva['jogador']} · {exibir_data(reserva['data'])} às {reserva['hora']}",
                                        color=TEXTO_SUAVE,
                                        size=TAMANHO_LEGENDA,
                                    ),
                                ],
                                expand=True,
                            ),
                            ft.OutlinedButton(
                                "Revisar",
                                height=48,
                                on_click=lambda e, item=reserva: abrir_dialogo_reserva(item),
                                width=100,
                            ),
                        ],
                        wrap=True,
                        run_spacing=ESPACAMENTO_1,
                    ),
                )
            )
    else:
        lista_reservas.controls.append(
            estado_vazio(
                ft.Icons.EVENT_AVAILABLE,
                "Nenhuma solicitação pendente",
                "Novos pedidos de reserva aparecerão aqui para você revisar.",
            )
        )

    card_horarios = cartao(
        ft.Column(
            [
                ft.Row(
                    [
                        ft.Icon(ft.Icons.CALENDAR_MONTH, color=AMBAR),
                        ft.Text(f"Solicitações pendentes ({len(reservas_pendentes)})", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
                    ],
                    spacing=ESPACAMENTO_2,
                ),
                lista_reservas,
            ],
            spacing=ESPACAMENTO_2,
        )
    )

    if page.route == "/gestor" and reservas_pendentes:
        abrir_dialogo_reserva(ctx, reservas_pendentes[0])

    return ft.View(
        [
            ft.AppBar(
                title=ft.Text("Painel do gestor"),
                bgcolor=ft.Colors.TRANSPARENT,
                actions=acoes_appbar(),
            ),
            ft.Container(
                content=ft.Column(
                    [header_gestor, botoes_gestao, card_resumo, card_proximos, card_minhas_quadras, card_horarios],
                    spacing=ESPACAMENTO_2,
                ),
                max_width=960,
            ),
        ],
        route="/gestor",
        scroll=ft.ScrollMode.AUTO,
        padding=24,
        spacing=ESPACAMENTO_3,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )


"""Painel do gestor: indicadores, próximos jogos, quadras e solicitações pendentes."""

import flet as ft

from database import (
    listar_proximos_jogos,
    listar_quadras_gestor,
    listar_reservas_pendentes,
    responder_reserva,
    resumo_gestor,
)
from ui.componentes import (
    botao_principal,
    cartao,
    estado_vazio,
    exibir_data,
    formatar_preco,
    link_whatsapp,
    numero_whatsapp,
)
from ui.tema import (
    AMBAR,
    ESPACAMENTO_1,
    ESPACAMENTO_2,
    ESPACAMENTO_3,
    FUNDO,
    LARANJA,
    RAIO_CONTROLE,
    SUPERFICIE_ELEVADA,
    TAMANHO_LEGENDA,
    TAMANHO_TITULO_CARTAO,
    TAMANHO_TITULO_TELA,
    TEXTO,
    TEXTO_ESCURO,
    TEXTO_SUAVE,
    VERDE,
    VERMELHO_SUAVE,
)


def abrir_dialogo_reserva(ctx, reserva):
    if ctx.dialogo_reserva_id == reserva["id"]:
        return
    ctx.dialogo_reserva_id = reserva["id"]

    def decidir(aceitar):
        ctx.fechar_dialogo()
        ctx.dialogo_reserva_id = None
        try:
            sucesso = responder_reserva(reserva["id"], ctx.sessao_usuario["id"], aceitar)
        except Exception:
            ctx.avisar("Não foi possível atualizar a reserva. Tente novamente.")
            ctx.reconstruir_rota()
            return
        if sucesso:
            ctx.avisar("Reserva aprovada." if aceitar else "Reserva recusada; horário liberado.")
        else:
            ctx.avisar("Esta solicitação já foi processada, expirou ou não pertence às suas quadras.")
        ctx.reconstruir_rota()

    def fechar(e):
        # "Depois": não reabre este pedido automaticamente; continua disponível em "Revisar".
        ctx.fechar_dialogo()
        ctx.dialogo_reserva_id = None
        ctx.reservas_adiadas.add(reserva["id"])

    ctx.abrir_dialogo(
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
                ft.TextButton("Depois", height=48, on_click=fechar),
                ft.FilledButton(
                    "Recusar",
                    height=48,
                    on_click=lambda e: decidir(False),
                    bgcolor=VERMELHO_SUAVE,
                    color=TEXTO_ESCURO,
                ),
                botao_principal("Aceitar", lambda e: decidir(True), ft.Icons.CHECK, largura=150, cor=VERDE),
            ],
        )
    )

def construir_tela_gestor(ctx):
    sessao_usuario = ctx.sessao_usuario
    navegar = ctx.navegar
    indicadores = resumo_gestor(sessao_usuario["id"])
    jogos_proximos = listar_proximos_jogos(sessao_usuario["id"])
    nome = sessao_usuario.get("nome_exibicao") or sessao_usuario.get("usuario")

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
                    f"Olá, {nome}",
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
            botao_principal("Dashboard e cupons", lambda e: navegar("/dashboard"), ft.Icons.INSIGHTS),
            ft.OutlinedButton(
                "Cadastrar quadra",
                icon=ft.Icons.ADD_BUSINESS,
                width=210,
                height=48,
                on_click=lambda e: navegar("/cadastrar"),
            ),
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
        # 1 por linha no celular, 2 no tablet, 4 no computador.
        return ft.Container(
            col={"xs": 12, "sm": 6, "lg": 3},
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
                ft.ResponsiveRow(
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
            mensagem = (
                f"Olá {jogo['jogador']}! Sua reserva confirmada para {jogo['quadra']} "
                f"em {exibir_data(jogo['data'])} às {jogo['hora']}. Até lá!"
            )
            tem_telefone = numero_whatsapp(jogo["telefone"])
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
                            ft.TextButton(
                                "WhatsApp",
                                icon=ft.Icons.CHAT,
                                url=link_whatsapp(mensagem, jogo["telefone"]) if tem_telefone else None,
                                disabled=not tem_telefone,
                                tooltip=None if tem_telefone else "O jogador não cadastrou um telefone.",
                                height=48,
                            ),
                        ],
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

    minhas_quadras = listar_quadras_gestor(sessao_usuario["id"])
    linhas_quadras = ft.Column(spacing=ESPACAMENTO_1)
    if minhas_quadras:
        for quadra in minhas_quadras:
            # No celular o nome fica em cima e os botões embaixo; no computador, lado a lado.
            linhas_quadras.controls.append(
                ft.ResponsiveRow(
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
                            col={"xs": 12, "md": 6},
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
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_OUTLINE,
                                    icon_color=VERMELHO_SUAVE,
                                    tooltip="Excluir quadra",
                                    on_click=lambda e, q=quadra: ctx.excluir_quadra(q["id"], q["nome"]),
                                ),
                            ],
                            col={"xs": 12, "md": 6},
                            wrap=True,
                            spacing=ESPACAMENTO_1,
                            alignment=ft.MainAxisAlignment.END,
                        ),
                    ],
                    run_spacing=ESPACAMENTO_1,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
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
                                on_click=lambda e, item=reserva: abrir_dialogo_reserva(ctx, item),
                                width=100,
                            ),
                        ],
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

    nao_adiadas = [item for item in reservas_pendentes if item["id"] not in ctx.reservas_adiadas]
    if ctx.page.route == "/gestor" and nao_adiadas:
        abrir_dialogo_reserva(ctx, nao_adiadas[0])

    return ft.View(
        [
            ft.AppBar(
                title=ft.Text("Painel do gestor"),
                bgcolor=ft.Colors.TRANSPARENT,
                actions=ctx.acoes_appbar(),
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


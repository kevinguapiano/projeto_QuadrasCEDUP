"""Telas da aplicação Quadra Search."""

from ui.tema import ESPACAMENTO_1, ESPACAMENTO_2, ESPACAMENTO_3
from ui.tema import TAMANHO_TITULO_TELA, TAMANHO_TITULO_CARTAO, TAMANHO_TEXTO, TAMANHO_LEGENDA
from ui.tema import RAIO_CARTAO, RAIO_CONTROLE, RAIO_CHIP

import asyncio
import sqlite3
import urllib.parse
from datetime import datetime, timedelta

import flet as ft

from database import (
    POLITICA_CANCELAMENTO_HORAS,
    agora_local,
    avaliar_reserva as avaliar_reserva_db,
    cancelar_reserva as cancelar_reserva_db,
    listar_reservas_jogador,
)

from ui.componentes import (
    botao_principal,
    cartao,
    campo_formulario,
    formatar_preco,
    exibir_data,
    estado_vazio,
    skeleton_cartao,
)

from ui.tema import (
    AMBAR,
    AREA_TOQUE,
    BORDA,
    SUPERFICIE,
    SUPERFICIE_ELEVADA,
    FUNDO,
    TEXTO,
    TEXTO_ESCURO,
    TEXTO_SUAVE,
    VERDE,
    VERMELHO_SUAVE,
    LARANJA,
)

def abrir_dialogo_avaliacao(ctx, reserva):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    estado_busca = ctx.estado_busca
    dialogo_reserva_aberto = ctx.dialogo_reserva_aberto
    botao_notificacao_atual = ctx.botao_notificacao_atual
    reserva_rapida = ctx.reserva_rapida
    navegar = ctx.navegar
    acoes_appbar = ctx.acoes_appbar
    selecao_nota = {"valor": 0}
    campo_comentario = campo_formulario(
        "Comentário (opcional)", multiline=True, min_lines=3, max_lines=5
    )
    texto_nota = ft.Text("Escolha de 1 a 5 estrelas", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA)
    erro_avaliacao = ft.Text(color=VERMELHO_SUAVE, size=TAMANHO_LEGENDA)
    botoes_estrelas = []

    def selecionar_nota(valor):
        selecao_nota["valor"] = valor
        texto_nota.value = f"{valor} de 5 estrelas"
        for indice, botao in enumerate(botoes_estrelas, start=1):
            botao.icon_color = TEXTO if indice <= valor else TEXTO_SUAVE
        page.update()

    botoes_estrelas.extend(
        ft.IconButton(
            icon=ft.Icons.STAR,
            icon_color=TEXTO_SUAVE,
            icon_size=34,
            tooltip=f"{nota} estrela(s)",
            on_click=lambda e, nota=nota: selecionar_nota(nota),
            width=48,
            height=48,
        )
        for nota in range(1, 6)
    )

    async def enviar_avaliacao(e):
        if selecao_nota["valor"] == 0:
            erro_avaliacao.value = "Selecione uma nota antes de enviar."
            page.update()
            return
        botao_enviar.disabled = True
        progresso_avaliacao.visible = True
        page.update()
        try:
            sucesso = await asyncio.to_thread(
                avaliar_reserva_db,
                reserva["id"],
                sessao_usuario["id"],
                selecao_nota["valor"],
                campo_comentario.value or "",
            )
        except ValueError as erro:
            botao_enviar.disabled = False
            progresso_avaliacao.visible = False
            erro_avaliacao.value = "Não foi possível enviar a avaliação. Confira se a reserva já foi concluída."
            page.update()
            return
        except sqlite3.Error:
            botao_enviar.disabled = False
            progresso_avaliacao.visible = False
            erro_avaliacao.value = "Não foi possível salvar sua avaliação. Tente novamente."
            page.update()
            return
        except Exception:
            botao_enviar.disabled = False
            progresso_avaliacao.visible = False
            erro_avaliacao.value = "Não foi possível concluir a avaliação. Tente novamente."
            page.update()
            return
        if not sucesso:
            botao_enviar.disabled = False
            progresso_avaliacao.visible = False
            erro_avaliacao.value = "Esta reserva não está mais disponível para avaliação."
            page.update()
            return
        ctx.recarregar_quadras()
        ctx.reservas_jogador_cache.pop(sessao_usuario["id"], None)
        page.pop_dialog()
        page.snack_bar = ft.SnackBar(ft.Text("Avaliação enviada. Obrigado pelo comentário!"))
        page.snack_bar.open = True
        ctx.reconstruir_rota()

    progresso_avaliacao = ft.ProgressRing(visible=False, width=18, height=18, color=LARANJA, stroke_width=2)
    botao_enviar = botao_principal("Enviar avaliação", enviar_avaliacao, ft.Icons.SEND, largura=190)
    page.show_dialog(
        ft.AlertDialog(
            modal=True,
            title=ft.Text(f"Avaliar {reserva['quadra']}"),
            content=ft.Column(
                [
                    ft.Text("Como foi sua experiência?", color=TEXTO_SUAVE),
                    ft.Row(botoes_estrelas, alignment=ft.MainAxisAlignment.CENTER, spacing=ESPACAMENTO_1),
                    texto_nota,
                    campo_comentario,
                    erro_avaliacao,
                    progresso_avaliacao,
                ],
                tight=True,
                width=min(420, max(260, (page.width or 412) - 48)),
                spacing=ESPACAMENTO_2,
            ),
            actions=[
                ft.OutlinedButton("Cancelar", height=48, on_click=lambda e: page.pop_dialog()),
                botao_enviar,
            ],
        )
    )

def construir_tela_minhas_reservas(ctx):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    navegar = ctx.navegar
    agora = agora_local()
    cache_reservas = getattr(ctx, "reservas_jogador_cache", {})
    carregando = sessao_usuario["id"] not in cache_reservas
    reservas = cache_reservas.get(sessao_usuario["id"], [])

    def inicio_reserva(reserva):
        try:
            return datetime.strptime(
                f"{reserva['data']} {reserva['hora']}", "%Y-%m-%d %H:%M"
            ).replace(tzinfo=agora.tzinfo)
        except (TypeError, ValueError):
            return None

    proximas = []
    historico = []
    for reserva in reservas:
        inicio = inicio_reserva(reserva)
        if (
            reserva["status"] in ("pendente", "aceita")
            and inicio is not None
            and inicio > agora
        ):
            proximas.append(reserva)
        else:
            historico.append(reserva)
    proximas.sort(key=lambda item: inicio_reserva(item) or datetime.max.replace(tzinfo=agora.tzinfo))
    historico.sort(
        key=lambda item: inicio_reserva(item) or datetime.min.replace(tzinfo=agora.tzinfo),
        reverse=True,
    )

    def rotulo_data(data):
        try:
            dia = datetime.strptime(data, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return exibir_data(data)
        hoje = agora_local().date()
        if dia == hoje:
            return "Hoje"
        if dia == hoje + timedelta(days=1):
            return "Amanhã"
        return dia.strftime("%d/%m")

    def texto_contagem(reserva, instante=None):
        instante = instante or agora_local()
        inicio = inicio_reserva(reserva)
        if inicio is None:
            return ""
        minutos = max(0, int((inicio - instante).total_seconds() // 60))
        horas, resto = divmod(minutos, 60)
        dias, horas = divmod(horas, 24)
        if dias:
            return f"começa em {dias}d {horas}h {resto:02d}min"
        if horas:
            return f"começa em {horas}h {resto:02d}min"
        return f"começa em {resto}min"

    def pedir_cancelamento(reserva):
        def confirmar(e):
            page.pop_dialog()
            try:
                sucesso, mensagem = cancelar_reserva_db(reserva["id"], sessao_usuario["id"])
            except sqlite3.Error:
                sucesso = False
                mensagem = "Não foi possível cancelar a reserva. Tente novamente."
            page.snack_bar = ft.SnackBar(ft.Text(mensagem))
            page.snack_bar.open = True
            if sucesso:
                ctx.recarregar_quadras()
                ctx.reservas_jogador_cache.pop(sessao_usuario["id"], None)
                ctx.reconstruir_rota()
            else:
                page.update()

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Cancelar esta reserva?"),
                content=ft.Column(
                    [
                        ft.Text(
                            f"{reserva['quadra']} · {rotulo_data(reserva['data'])} às {reserva['hora']}"
                        ),
                        ft.Container(
                            content=ft.Text(
                                f"Cancelamento grátis até {POLITICA_CANCELAMENTO_HORAS} horas antes do jogo.",
                                color=TEXTO_SUAVE,
                                weight="bold",
                                size=TAMANHO_LEGENDA,
                            ),
                            bgcolor=SUPERFICIE_ELEVADA,
                            border=ft.Border.all(1, BORDA),
                            border_radius=RAIO_CONTROLE,
                            padding=ESPACAMENTO_2,
                        ),
                    ],
                    tight=True,
                    spacing=ESPACAMENTO_2,
                ),
                actions=[
                    ft.OutlinedButton("Voltar", height=AREA_TOQUE, on_click=lambda e: page.pop_dialog()),
                    ft.FilledButton(
                        "Cancelar reserva",
                        height=AREA_TOQUE,
                        bgcolor=VERMELHO_SUAVE,
                        color=TEXTO_ESCURO,
                        on_click=confirmar,
                    ),
                ],
            )
        )

    controles_contagem = []

    def criar_cartao(reserva, proxima):
        status = reserva["status"]
        if proxima and status == "pendente":
            faixa = AMBAR
            status_texto = "Pendente"
        elif proxima and status == "aceita":
            faixa = VERDE
            status_texto = "Confirmada"
        else:
            faixa = TEXTO_SUAVE
            status_texto = {
                "aceita": "Encerrada" if reserva.get("concluida") else "Confirmada",
                "pendente": "Pendente",
                "recusada": "Recusada",
                "cancelada": "Cancelada",
            }.get(status, "Encerrada")

        jogadores = reserva.get("jogadores_previstos")
        valor_por_pessoa = (
            reserva["valor_total"] / int(jogadores)
            if jogadores and int(jogadores) > 0
            else None
        )
        data_reserva = rotulo_data(reserva["data"])
        acoes = [
            ft.OutlinedButton(
                "Ver quadra",
                icon=ft.Icons.ARROW_FORWARD,
                height=AREA_TOQUE,
                on_click=lambda e, q_id=reserva["quadra_id"]: navegar(f"/quadra/{q_id}"),
            ),
            ft.OutlinedButton(
                "Reservar de novo",
                icon=ft.Icons.REPLAY,
                height=AREA_TOQUE,
                on_click=lambda e, q_id=reserva["quadra_id"], hora=reserva["hora"]:
                ctx.reservar_novamente(q_id, hora),
            ),
        ]

        telefone = "".join(ch for ch in (reserva.get("gestor_telefone") or "") if ch.isdigit())
        if telefone and not telefone.startswith("55"):
            telefone = "55" + telefone
        mensagem_gestor = urllib.parse.quote(
            f"Olá {reserva.get('gestor_nome') or 'gestor'}, quero falar sobre minha reserva "
            f"na quadra {reserva['quadra']} em {data_reserva} às {reserva['hora']}.",
            safe="",
        )
        destino_gestor = (
            f"https://wa.me/{telefone}?text={mensagem_gestor}"
            if telefone
            else f"https://wa.me/?text={mensagem_gestor}"
        )
        acoes.append(
            ft.OutlinedButton(
                "WhatsApp gestor",
                icon=ft.Icons.CHAT,
                height=AREA_TOQUE,
                url=destino_gestor,
                disabled=not bool(telefone),
                tooltip=None if telefone else "O gestor ainda não cadastrou um telefone.",
            )
        )

        if proxima:
            convite = urllib.parse.quote(
                f"Bora jogar! Quadra {reserva['quadra']}, dia {data_reserva} às {reserva['hora']}. "
                f"Dá {formatar_preco(valor_por_pessoa or reserva['valor_total'])} por pessoa. Confirma aí!",
                safe="",
            )
            acoes.append(
                ft.OutlinedButton(
                    "Convidar amigos",
                    icon=ft.Icons.SHARE,
                    height=AREA_TOQUE,
                    url=f"https://wa.me/?text={convite}",
                )
            )
            if status in ("pendente", "aceita"):
                acoes.append(
                    ft.OutlinedButton(
                        "Cancelar",
                        icon=ft.Icons.CANCEL_OUTLINED,
                        height=AREA_TOQUE,
                        on_click=lambda e, item=reserva: pedir_cancelamento(item),
                    )
                )
        elif (
            status == "aceita"
            and reserva.get("concluida")
            and reserva.get("avaliacao_id") is None
        ):
            acoes.append(
                ft.OutlinedButton(
                    "Avaliar",
                    icon=ft.Icons.STAR,
                    height=AREA_TOQUE,
                    on_click=lambda e, item=reserva: abrir_dialogo_avaliacao(ctx, item),
                )
            )

        itens = [
            ft.Row(
                [
                    ft.Text(
                        reserva["quadra"],
                        color=TEXTO,
                        size=TAMANHO_TITULO_CARTAO,
                        weight="bold",
                        expand=True,
                    ),
                    ft.Container(
                        content=ft.Text(status_texto, color=TEXTO_ESCURO, size=TAMANHO_LEGENDA, weight="bold"),
                        bgcolor=faixa,
                        border_radius=RAIO_CHIP,
                        padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
                    ),
                ],
                wrap=True,
                run_spacing=ESPACAMENTO_1,
            ),
            ft.Row(
                [
                    ft.Icon(ft.Icons.CALENDAR_MONTH, color=faixa, size=18),
                    ft.Text(data_reserva, color=TEXTO, weight="bold"),
                    ft.Text("·", color=TEXTO_SUAVE),
                    ft.Text(reserva["hora"], color=TEXTO, weight="bold"),
                ],
                spacing=ESPACAMENTO_1,
                wrap=True,
            ),
            ft.Text(
                f"{reserva['duracao_minutos']} min · Total {formatar_preco(reserva['valor_total'])}",
                color=TEXTO_SUAVE,
                size=TAMANHO_TEXTO,
            ),
        ]
        if valor_por_pessoa is not None:
            itens.append(
                ft.Text(
                    f"{formatar_preco(valor_por_pessoa)} por pessoa · {jogadores} jogadores",
                    color=LARANJA,
                    size=TAMANHO_LEGENDA,
                )
            )
        if proxima:
            contador = ft.Text(texto_contagem(reserva), color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, weight="bold")
            controles_contagem.append((reserva, contador))
            itens.append(contador)
        itens.append(
            ft.Row(
                acoes,
                spacing=ESPACAMENTO_1,
                run_spacing=ESPACAMENTO_1,
                wrap=True,
            )
        )

        conteudo = ft.Container(
            content=ft.Column(itens, spacing=ESPACAMENTO_2),
            padding=ESPACAMENTO_2,
            expand=True,
        )
        return ft.Container(
            content=ft.Row(
                [ft.Container(width=8, bgcolor=faixa), conteudo],
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            ),
            bgcolor=SUPERFICIE,
            border=ft.Border.all(1, BORDA),
            border_radius=RAIO_CARTAO,
            clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        )

    def conteudo_aba(lista, proxima, titulo, mensagem):
        if carregando:
            return ft.Column(
                [skeleton_cartao(altura=224) for _ in range(2)],
                spacing=ESPACAMENTO_2,
                scroll=ft.ScrollMode.AUTO,
                expand=True,
            )
        if not lista:
            return ft.Column(
                [
                    estado_vazio(
                        ft.Icons.EVENT_BUSY,
                        titulo,
                        mensagem,
                        "Encontrar quadras",
                        lambda e: navegar("/home"),
                    )
                ],
                scroll=ft.ScrollMode.AUTO,
                expand=True,
            )
        return ft.Column(
            [criar_cartao(reserva, proxima) for reserva in lista],
            spacing=ESPACAMENTO_2,
            scroll=ft.ScrollMode.AUTO,
            expand=True,
        )

    aba_proximas = conteudo_aba(
        proximas,
        True,
        "Nenhuma reserva próxima",
        "Encontre uma quadra e planeje sua próxima partida.",
    )
    aba_historico = conteudo_aba(
        historico,
        False,
        "Seu histórico está vazio",
        "Suas partidas passadas e reservas encerradas aparecerão aqui.",
    )
    tabs = ft.Tabs(
        content=ft.Column(
            [
                ft.TabBar(
                    tabs=[
                        ft.Tab(label="Próximas", icon=ft.Icons.UPCOMING),
                        ft.Tab(label="Histórico", icon=ft.Icons.HISTORY),
                    ],
                    indicator_color=LARANJA,
                    label_color=LARANJA,
                    unselected_label_color=TEXTO_SUAVE,
                    divider_color=BORDA,
                ),
                ft.TabBarView(controls=[aba_proximas, aba_historico], expand=True),
            ],
            spacing=ESPACAMENTO_1,
            expand=True,
        ),
        length=2,
        selected_index=0,
        expand=True,
    )

    async def atualizar_contagens():
        while page.route == "/minhas-reservas":
            await asyncio.sleep(60)
            if page.route != "/minhas-reservas":
                return
            instante = agora_local()
            if any(
                inicio_reserva(reserva) is not None
                and inicio_reserva(reserva) <= instante
                for reserva, _controle in controles_contagem
            ):
                ctx.reservas_jogador_cache.pop(sessao_usuario["id"], None)
                ctx.reconstruir_rota()
                return
            for reserva, controle in controles_contagem:
                controle.value = texto_contagem(reserva, instante)
            page.update()

    if proximas:
        page.run_task(atualizar_contagens)

    view = ft.View(
        [
            ft.AppBar(
                title=ft.Text("Minhas reservas"),
                bgcolor=ft.Colors.TRANSPARENT,
                actions=ctx.acoes_appbar(),
            ),
            ft.Container(
                max_width=960,
                expand=True,
                content=ft.Column(
                    [
                        ft.Text("Sua agenda de jogo", size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
                        ft.Text("Acompanhe suas próximas partidas e o histórico de reservas.", color=TEXTO_SUAVE),
                        ft.Row(
                            [
                                ft.Text(f"{len(proximas)} próximas", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                                ft.Text(f"{len(historico)} no histórico", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                            ],
                            spacing=ESPACAMENTO_2,
                        ),
                        tabs,
                    ],
                    spacing=ESPACAMENTO_2,
                    expand=True,
                ),
            ),
        ],
        route="/minhas-reservas",
        padding=ESPACAMENTO_2,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )

    if carregando:
        async def carregar_reservas():
            await asyncio.sleep(0.05)
            if page.route != "/minhas-reservas":
                return
            try:
                ctx.reservas_jogador_cache[sessao_usuario["id"]] = await asyncio.to_thread(
                    listar_reservas_jogador, sessao_usuario["id"]
                )
            except sqlite3.Error:
                page.snack_bar = ft.SnackBar(ft.Text("Não foi possível carregar suas reservas. Tente novamente."))
                page.snack_bar.open = True
                ctx.reservas_jogador_cache[sessao_usuario["id"]] = []
            if page.route == "/minhas-reservas" and page.views:
                page.views[-1] = construir_tela_minhas_reservas(ctx)
                page.update()

        page.run_task(carregar_reservas)
    return view

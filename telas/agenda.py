"""Telas da aplicação Quadra Search."""

from ui.tema import ESPACAMENTO_1, ESPACAMENTO_2, ESPACAMENTO_3
from ui.tema import TAMANHO_TITULO_TELA, TAMANHO_TITULO_CARTAO, TAMANHO_TEXTO, TAMANHO_LEGENDA
from ui.tema import RAIO_CARTAO, RAIO_CONTROLE, RAIO_CHIP

import math
import sqlite3
import urllib.parse
from datetime import date, datetime, timedelta

import flet as ft

from database import (
    agora_local,
    configurar_horarios,
    criar_bloqueio,
    listar_bloqueios,
    remover_bloqueio,
    obter_grade_semana,
    responder_reserva,
)

from ui.componentes import (
    botao_principal,
    cartao,
    campo_formulario,
    exibir_data,
    estado_vazio,
)

from ui.tema import (
    AMBAR,
    BORDA,
    FUNDO,
    SUPERFICIE,
    SUPERFICIE_ELEVADA,
    TEXTO,
    TEXTO_ESCURO,
    TEXTO_SUAVE,
    VERDE,
    VERMELHO_SUAVE,
)

def construir_tela_agenda(ctx, quadra_id):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    estado_busca = ctx.estado_busca
    dialogo_reserva_aberto = ctx.dialogo_reserva_aberto
    botao_notificacao_atual = ctx.botao_notificacao_atual
    reserva_rapida = ctx.reserva_rapida
    navegar = ctx.navegar
    acoes_appbar = ctx.acoes_appbar
    minhas_quadras_agenda = [
        item for item in ctx.quadras if item.get("owner_id") == sessao_usuario["id"]
    ]
    quadra = next(
        (
            item for item in ctx.quadras
            if item["id"] == quadra_id and item.get("owner_id") == sessao_usuario["id"]
        ),
        None,
    )
    if quadra is None or sessao_usuario["tipo"] != "gestor":
        return ft.View(
            [ft.Text("Você não tem permissão para configurar esta agenda.", color=VERMELHO_SUAVE)],
            route="/gestor",
            bgcolor=FUNDO,
        )

    opcoes_hora = [
        ft.DropdownOption(key=f"{hora:02d}:00", text=f"{hora:02d}:00")
        for hora in range(24)
    ]
    abertura = ft.Dropdown(
        label="Abre às",
        value=quadra["abertura"],
        options=opcoes_hora,
        width=180,
        bgcolor=SUPERFICIE,
    )
    fechamento = ft.Dropdown(
        label="Fecha às",
        value=quadra["fechamento"],
        options=opcoes_hora,
        width=180,
        bgcolor=SUPERFICIE,
    )
    duracao = ft.Dropdown(
        label="Duração de cada horário",
        value=str(quadra["duracao_slot"]),
        options=[
            ft.DropdownOption(key=str(minutos), text=f"{minutos} minutos")
            for minutos in (30, 60, 90, 120)
        ],
        width=240,
        bgcolor=SUPERFICIE,
    )
    erro = ft.Text(color=VERMELHO_SUAVE, size=TAMANHO_LEGENDA)

    seletor_quadra = ft.Dropdown(
        label="Quadra",
        value=str(quadra_id),
        options=[
            ft.DropdownOption(key=str(item["id"]), text=item["nome"])
            for item in minhas_quadras_agenda
        ],
        width=320,
        on_select=lambda e: navegar(f"/agenda/{int(e.control.value)}"),
        visible=len(minhas_quadras_agenda) > 1,
    )
    data_bloqueio = campo_formulario(
        "Data (AAAA-MM-DD)", value=agora_local().date().isoformat(), width=220
    )
    hora_inicio_bloqueio = ft.Dropdown(
        label="Das",
        value="18:00",
        options=opcoes_hora,
        width=130,
        bgcolor=SUPERFICIE,
    )
    hora_fim_bloqueio = ft.Dropdown(
        label="Até",
        value="20:00",
        options=opcoes_hora,
        width=130,
        bgcolor=SUPERFICIE,
    )
    motivo_bloqueio = ft.Dropdown(
        label="Motivo",
        value="Manutenção",
        options=[
            ft.DropdownOption(key="Manutenção", text="Manutenção"),
            ft.DropdownOption(key="Uso próprio", text="Uso próprio"),
        ],
        width=220,
        bgcolor=SUPERFICIE,
    )

    def atualizar_agenda(mensagem=None):
        ctx.recarregar_quadras()
        if mensagem:
            page.snack_bar = ft.SnackBar(ft.Text(mensagem))
            page.snack_bar.open = True
        navegar(f"/agenda/{quadra_id}")

    def salvar_bloqueio(e):
        try:
            resultado = criar_bloqueio(
                quadra_id,
                sessao_usuario["id"],
                data_bloqueio.value,
                hora_inicio_bloqueio.value,
                hora_fim_bloqueio.value,
                motivo_bloqueio.value,
            )
        except ValueError as erro_bloqueio:
            erro.value = "Confira a data e a faixa de horários e tente novamente."
            page.update()
            return
        except sqlite3.Error:
            erro.value = "Não foi possível bloquear essa faixa. Tente novamente."
            page.update()
            return
        if not resultado:
            erro.value = "Não foi possível bloquear esta quadra."
            page.update()
            return
        atualizar_agenda("Horário bloqueado.")

    bloqueios = listar_bloqueios(quadra_id, sessao_usuario["id"])
    quantidade_slots_bloqueados = sum(
        1
        for dia in quadra["grade_horarios"]
        for slot in dia["slots"]
        if slot.get("bloqueado")
    )
    aviso_bloqueios = ft.Container(
        content=ft.Row(
            [
                ft.Icon(ft.Icons.BLOCK, color=AMBAR),
                ft.Text(
                    f"Há {quantidade_slots_bloqueados} horário(s) bloqueado(s) nesta agenda.",
                    color=TEXTO,
                ),
            ],
            spacing=ESPACAMENTO_2,
        ),
        bgcolor=SUPERFICIE_ELEVADA,
        border_radius=RAIO_CONTROLE,
        padding=ESPACAMENTO_2,
    ) if quantidade_slots_bloqueados else ft.Text(
        "Nenhum horário bloqueado nesta agenda.", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA
    )

    lista_bloqueios = ft.Column(spacing=ESPACAMENTO_1)
    if bloqueios:
        for bloqueio in bloqueios:
            lista_bloqueios.controls.append(
                ft.Row(
                    [
                        ft.Column(
                            [
                                ft.Text(
                                    f"{exibir_data(bloqueio['data'])} · "
                                    f"{bloqueio['hora_inicio']}–{bloqueio['hora_fim']}",
                                    color=TEXTO,
                                    weight="bold",
                                ),
                                ft.Text(bloqueio["motivo"], color=AMBAR, size=TAMANHO_LEGENDA),
                            ],
                            expand=True,
                            spacing=ESPACAMENTO_1,
                        ),
                        ft.TextButton(
                            "Desbloquear",
                            icon=ft.Icons.LOCK_OPEN,
                            tooltip="Desbloquear esta faixa de horário",
                            height=48,
                            on_click=lambda e, item=bloqueio: desbloquear_horario(item),
                        ),
                    ],
                    wrap=True,
                )
            )
    else:
        lista_bloqueios.controls.append(
            estado_vazio(
                ft.Icons.LOCK_OPEN,
                "Nenhum horário bloqueado",
                "Os bloqueios de manutenção ou uso próprio aparecerão aqui.",
            )
        )

    def aplicar_desbloqueio(bloqueio_id):
        try:
            sucesso = remover_bloqueio(bloqueio_id, sessao_usuario["id"])
        except sqlite3.Error:
            page.snack_bar = ft.SnackBar(ft.Text("Não foi possível remover o bloqueio. Tente novamente."))
            page.snack_bar.open = True
            page.update()
            return
        if sucesso:
            atualizar_agenda("Bloqueio removido e horários liberados quando disponíveis.")
        else:
            erro.value = "Este bloqueio não existe ou não pertence às suas quadras."
            page.update()

    def desbloquear_horario(bloqueio):
        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                title=ft.Text("Desbloquear horário?"),
                content=ft.Text(
                    f"Liberar {exibir_data(bloqueio['data'])}, das {bloqueio['hora_inicio']} "
                    f"às {bloqueio['hora_fim']} ({bloqueio['motivo']})?"
                ),
                actions=[
                    ft.OutlinedButton("Voltar", height=48, on_click=lambda e: page.pop_dialog()),
                    ft.FilledButton(
                        "Desbloquear",
                        height=48,
                        bgcolor=VERDE,
                        color=TEXTO,
                        on_click=lambda e, item_id=bloqueio["id"]: (
                            page.pop_dialog(), aplicar_desbloqueio(item_id)
                        ),
                    ),
                ],
            )
        )

    def salvar_agenda(e):
        try:
            sucesso = configurar_horarios(
                quadra_id,
                sessao_usuario["id"],
                abertura.value,
                fechamento.value,
                int(duracao.value),
            )
        except ValueError as erro_agenda:
            erro.value = "Não foi possível alterar a agenda. Verifique se há reservas nesse período."
            page.update()
            return
        except sqlite3.Error:
            erro.value = "Não foi possível atualizar a agenda. Tente novamente."
            page.update()
            return
        if not sucesso:
            erro.value = "Não foi possível atualizar esta agenda."
            page.update()
            return
        ctx.recarregar_quadras()
        page.snack_bar = ft.SnackBar(ft.Text("Agenda atualizada para os próximos 14 dias."))
        page.snack_bar.open = True
        navegar("/gestor")

    def data_curta(valor):
        dia = date.fromisoformat(valor)
        hoje = agora_local().date()
        if dia == hoje:
            return "Hoje\n" + dia.strftime("%d/%m")
        if dia == hoje + timedelta(days=1):
            return "Amanhã\n" + dia.strftime("%d/%m")
        return dia.strftime("%a\n%d/%m").replace("Mon", "Seg").replace("Tue", "Ter").replace("Wed", "Qua").replace("Thu", "Qui").replace("Fri", "Sex").replace("Sat", "Sáb").replace("Sun", "Dom")

    def abrir_detalhes_reserva(item):
        telefone = "".join(c for c in (item.get("telefone") or "") if c.isdigit())
        if telefone and not telefone.startswith("55"):
            telefone = "55" + telefone
        mensagem = urllib.parse.quote(
            f"Olá {item.get('jogador') or 'jogador'}, sobre sua reserva em {quadra['nome']} "
            f"no dia {exibir_data(item['data'])} às {item['hora']}.", safe=""
        )
        acoes = [
            ft.OutlinedButton("Fechar", height=48, on_click=lambda e: page.pop_dialog()),
        ]
        acoes.insert(0, ft.OutlinedButton(
            "WhatsApp", icon=ft.Icons.CHAT,
            url=f"https://wa.me/{telefone}?text={mensagem}" if telefone else None,
            disabled=not bool(telefone),
            tooltip=None if telefone else "O jogador não cadastrou um telefone.",
            height=48,
        ))
        if item.get("reserva_status") == "pendente":
            def decidir(aceitar):
                page.pop_dialog()
                try:
                    sucesso = responder_reserva(item["reserva_id"], sessao_usuario["id"], aceitar)
                except (ValueError, sqlite3.Error):
                    sucesso = False
                page.snack_bar = ft.SnackBar(ft.Text(
                    ("Reserva aprovada." if aceitar else "Reserva recusada e horário liberado.")
                    if sucesso else "Não foi possível atualizar esta solicitação."
                ))
                page.snack_bar.open = True
                ctx.reconstruir_rota(page.route)
            acoes.insert(0, ft.FilledButton(
                "Recusar", height=48, bgcolor=VERMELHO_SUAVE,
                on_click=lambda e: decidir(False),
            ))
            acoes.insert(0, ft.FilledButton(
                "Aceitar", height=48, bgcolor=VERDE,
                on_click=lambda e: decidir(True),
            ))
        page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text("Detalhes da reserva"),
            content=ft.Column([
                ft.Text(item.get("jogador") or "Jogador", weight="bold"),
                ft.Text(item.get("telefone") or "Telefone não informado"),
                ft.Text(f"{quadra['nome']} · {exibir_data(item['data'])} às {item['hora']}"),
                ft.Text(f"Duração: {item.get('duracao_minutos') or quadra['duracao_slot']} min"),
                ft.Text(f"Status: {item.get('reserva_status', '').capitalize()}"),
            ], tight=True, spacing=ESPACAMENTO_2),
            actions=acoes,
        ))

    def bloquear_slot(item):
        fim_minutos = int(item["hora"][:2]) * 60 + int(item["hora"][3:]) + quadra["duracao_slot"]
        fim = "23:59" if fim_minutos >= 24 * 60 else f"{fim_minutos // 60:02d}:{fim_minutos % 60:02d}"
        page.show_dialog(ft.AlertDialog(
            modal=True,
            title=ft.Text("Bloquear horário?"),
            content=ft.Text(
                f"Bloquear {exibir_data(item['data'])}, das {item['hora']} às {fim} "
                "para manutenção ou uso próprio?"
            ),
            actions=[
                ft.OutlinedButton("Voltar", height=48, on_click=lambda e: page.pop_dialog()),
                ft.FilledButton("Bloquear", icon=ft.Icons.BLOCK, height=48,
                    on_click=lambda e: confirmar_bloqueio(item, fim)),
            ],
        ))

    def confirmar_bloqueio(item, fim):
        page.pop_dialog()
        try:
            sucesso = criar_bloqueio(
                quadra_id, sessao_usuario["id"], item["data"], item["hora"], fim, "Uso próprio"
            )
        except (ValueError, sqlite3.Error):
            sucesso = False
        page.snack_bar = ft.SnackBar(ft.Text(
            "Horário bloqueado." if sucesso else "Não foi possível bloquear esse horário."
        ))
        page.snack_bar.open = True
        ctx.recarregar_quadras()
        ctx.reconstruir_rota(page.route)

    inicio_semana = agora_local().date().isoformat()
    dados_semana = obter_grade_semana(quadra_id, sessao_usuario["id"], inicio_semana)
    por_data_hora = {(item["data"], item["hora"]): item for item in dados_semana}
    horas_semana = sorted({item["hora"] for item in dados_semana})

    def celula_grade(item):
        if item is None:
            return ft.Container(width=82, height=44)
        inicio_item = datetime.strptime(f"{item['data']} {item['hora']}", "%Y-%m-%d %H:%M").replace(tzinfo=agora_local().tzinfo)
        if item.get("bloqueado") or not item.get("livre") and not item.get("reserva_id"):
            cor, texto = "#424242", "Bloqueado"
        elif item.get("reserva_status") == "aceita":
            cor, texto = "#424242", "Reservado"
        elif item.get("reserva_status") == "pendente":
            cor, texto = AMBAR, "Pendente"
        elif item.get("livre") and inicio_item > agora_local():
            cor, texto = VERDE, "Livre"
        else:
            cor, texto = "#424242", "Indisponível"
        callback = (
            (lambda e, registro=item: abrir_detalhes_reserva(registro))
            if item.get("reserva_id") else
            (lambda e, registro=item: bloquear_slot(registro))
            if texto == "Livre" else None
        )
        return ft.Container(
            content=ft.Text(
                texto,
                size=TAMANHO_LEGENDA,
                color=TEXTO_ESCURO if cor in (VERDE, AMBAR) else TEXTO,
                text_align=ft.TextAlign.CENTER,
            ),
            width=82, height=44, alignment=ft.Alignment(0, 0),
            bgcolor=cor, border_radius=RAIO_CONTROLE,
            tooltip=("Ver reserva" if item.get("reserva_id") else "Bloquear horário" if callback else texto),
            on_click=callback,
        )

    colunas_grade = [ft.DataColumn(ft.Text("Hora", weight="bold"))]
    colunas_grade.extend(ft.DataColumn(ft.Text(data_curta((agora_local().date() + timedelta(days=i)).isoformat()), text_align=ft.TextAlign.CENTER)) for i in range(7))
    linhas_grade = []
    for hora in horas_semana:
        celulas = [ft.DataCell(ft.Text(hora, weight="bold"))]
        for indice in range(7):
            dia = (agora_local().date() + timedelta(days=indice)).isoformat()
            celulas.append(ft.DataCell(celula_grade(por_data_hora.get((dia, hora)))))
        linhas_grade.append(ft.DataRow(cells=celulas))
    tabela_grade = ft.DataTable(
        columns=colunas_grade,
        rows=linhas_grade,
        column_spacing=ESPACAMENTO_1,
        horizontal_margin=ESPACAMENTO_1,
        data_row_min_height=52,
        data_row_max_height=56,
    )
    visao_grade = ft.Column(
        [ft.Row([tabela_grade], scroll=ft.ScrollMode.ALWAYS)],
        scroll=ft.ScrollMode.AUTO,
        height=440,
    )
    lista_semana = ft.Column(spacing=ESPACAMENTO_1)
    for item in dados_semana:
        celula = celula_grade(item)
        lista_semana.controls.append(ft.Row([
            ft.Text(f"{data_curta(item['data']).replace(chr(10), ' ')} · {item['hora']}", width=150),
            celula,
            ft.Text(item.get("jogador") or "", color=TEXTO_SUAVE, expand=True),
        ], wrap=True, spacing=ESPACAMENTO_2))
    visao_lista = ft.Column(lista_semana.controls, spacing=ESPACAMENTO_1, scroll=ft.ScrollMode.AUTO, height=440)
    alternancia_agenda = ft.SegmentedButton(
        selected={ctx.modo_agenda},
        segments=[
            ft.Segment(value="lista", label=ft.Text("Lista"), icon=ft.Icon(ft.Icons.VIEW_LIST)),
            ft.Segment(value="grade", label=ft.Text("Grade"), icon=ft.Icon(ft.Icons.GRID_VIEW)),
        ],
        on_change=lambda e: (setattr(ctx, "modo_agenda", next(iter(e.control.selected))), ctx.reconstruir_rota(page.route)),
    )
    visao_agenda = visao_grade if ctx.modo_agenda == "grade" else visao_lista
    legenda_grade = ft.Row([
        ft.Container(ft.Text("Livre", size=TAMANHO_LEGENDA, color=TEXTO_ESCURO), bgcolor=VERDE, padding=ESPACAMENTO_1, border_radius=RAIO_CONTROLE),
        ft.Container(ft.Text("Reservado", size=TAMANHO_LEGENDA, color=TEXTO), bgcolor="#424242", padding=ESPACAMENTO_1, border_radius=RAIO_CONTROLE),
        ft.Container(ft.Text("Pendente", size=TAMANHO_LEGENDA, color=TEXTO_ESCURO), bgcolor=AMBAR, padding=ESPACAMENTO_1, border_radius=RAIO_CONTROLE),
        ft.Container(ft.Text("Bloqueado", size=TAMANHO_LEGENDA), bgcolor="#424242", padding=ESPACAMENTO_1, border_radius=RAIO_CONTROLE),
    ], wrap=True, spacing=ESPACAMENTO_1)
    cartao_semana = cartao(ft.Column([
        ft.Row([
            ft.Text("Agenda da semana", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO, expand=True),
            alternancia_agenda,
        ], wrap=True, spacing=ESPACAMENTO_2),
        legenda_grade,
        visao_agenda if dados_semana else estado_vazio(
            ft.Icons.CALENDAR_MONTH,
            "Sem horários nesta semana",
            "Configure a agenda da quadra para exibir os próximos sete dias.",
        ),
    ], spacing=ESPACAMENTO_2), padding=ESPACAMENTO_2)

    return ft.View(
        [
            ft.AppBar(
                title=ft.Text("Configurar agenda"),
                bgcolor=ft.Colors.TRANSPARENT,
                actions=acoes_appbar(),
            ),
            ft.Container(
                max_width=720,
                content=ft.Column(
                    [
                        cartao(
                            ft.Column(
                                [
                                    ft.Text("Gerenciar agenda", size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
                                    seletor_quadra,
                                    ft.Text(
                                        "Esses horários serão repetidos nos próximos 14 dias. "
                                        "Reservas existentes precisam caber na nova grade.",
                                        color=TEXTO_SUAVE,
                                    ),
                                    ft.Row([abertura, fechamento], wrap=True, spacing=ESPACAMENTO_2),
                                    duracao,
                                    ft.Row(
                                        [botao_principal("Salvar agenda", salvar_agenda, ft.Icons.SAVE)],
                                        alignment=ft.MainAxisAlignment.END,
                                    ),
                                ],
                                spacing=ESPACAMENTO_2,
                            ),
                            padding=ESPACAMENTO_3,
                        ),
                        cartao(
                            ft.Column(
                                [
                                    ft.Text("Bloquear horários", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
                                    ft.Text(
                                        "Use para manutenção ou uso próprio. Reservas ativas impedem o bloqueio.",
                                        color=TEXTO_SUAVE,
                                        size=TAMANHO_LEGENDA,
                                    ),
                                    ft.Row([data_bloqueio, hora_inicio_bloqueio, hora_fim_bloqueio], wrap=True, spacing=ESPACAMENTO_2),
                                    ft.Row(
                                        [motivo_bloqueio, botao_principal("Bloquear faixa", salvar_bloqueio, ft.Icons.BLOCK, largura=180)],
                                        wrap=True,
                                        spacing=ESPACAMENTO_2,
                                    ),
                                    erro,
                                    aviso_bloqueios,
                                    ft.Divider(color=BORDA),
                                    ft.Text("Bloqueios cadastrados", weight="bold", color=TEXTO),
                                    lista_bloqueios,
                                ],
                                spacing=ESPACAMENTO_2,
                            ),
                            padding=ESPACAMENTO_3,
                        ),
                        cartao_semana,
                    ],
                    spacing=ESPACAMENTO_2,
                ),
            ),
        ],
        route=f"/agenda/{quadra_id}",
        scroll=ft.ScrollMode.AUTO,
        padding=24,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )

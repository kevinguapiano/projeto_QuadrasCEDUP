"""Home: descoberta rápida de quadras, horários e filtros de busca."""

import asyncio
import sqlite3
from datetime import datetime, timedelta

import flet as ft

from database import (
    agora_local,
    alternar_favorito,
    listar_favoritos_ids,
    listar_proximos_horarios_livres_todas,
    listar_ultimas_quadras_reservadas,
    renovar_grade_horarios,
)
from ui.componentes import cartao_quadra, estado_vazio, skeleton_cartao
from ui.tema import (
    AREA_TOQUE,
    BORDA,
    COMODIDADES_DISPONIVEIS,
    ESPACAMENTO_1,
    ESPACAMENTO_2,
    ESPACAMENTO_3,
    FUNDO,
    LARANJA,
    RAIO_CHIP,
    RAIO_CONTROLE,
    SUPERFICIE,
    SUPERFICIE_ELEVADA,
    TAMANHO_LEGENDA,
    TAMANHO_TEXTO,
    TAMANHO_TITULO_CARTAO,
    TAMANHO_TITULO_TELA,
    TEXTO,
    TEXTO_ESCURO,
    TEXTO_SUAVE,
    VERDE,
)


ICONES_CATEGORIA = {
    "Sintético": ft.Icons.SPORTS_SOCCER,
    "Salão": ft.Icons.SPORTS_HANDBALL,
    "Areia": ft.Icons.BEACH_ACCESS,
    "Espaço Gourmet": ft.Icons.OUTDOOR_GRILL,
}


def _nota_media(quadra):
    try:
        return float(str(quadra.get("nota", "0")).replace(",", "."))
    except (TypeError, ValueError):
        return 0.0


def _inicio_slot(data, hora, fuso):
    try:
        return datetime.strptime(f"{data} {hora}", "%Y-%m-%d %H:%M").replace(tzinfo=fuso)
    except (TypeError, ValueError):
        return None


def construir_tela_home(ctx):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    estado_busca = ctx.estado_busca
    navegar = ctx.navegar

    def atualizar_visual_filtros():
        for chip in chips_categoria:
            ativo = chip.data == estado_busca["filtro_ativo"]
            chip.bgcolor = SUPERFICIE_ELEVADA
            chip.border = ft.Border.all(1, TEXTO_SUAVE if ativo else BORDA)
            icone, texto = chip.content.controls
            icone.color = TEXTO if ativo else TEXTO_SUAVE
            texto.color = TEXTO
        livre_hoje_chip.bgcolor = SUPERFICIE_ELEVADA
        livre_hoje_chip.border = ft.Border.all(1, VERDE if estado_busca["livre_hoje"] else BORDA)
        icone_livre, texto_livre = livre_hoje_chip.content.controls
        icone_livre.color = VERDE
        texto_livre.color = TEXTO
        for chip in chips_comodidades:
            ativo = chip.data in estado_busca["comodidades"]
            chip.bgcolor = SUPERFICIE_ELEVADA
            chip.border = ft.Border.all(1, TEXTO_SUAVE if ativo else BORDA)
            chip.content.color = TEXTO
        favoritos_chip.bgcolor = SUPERFICIE_ELEVADA
        favoritos_chip.border = ft.Border.all(1, TEXTO_SUAVE if estado_busca["so_favoritas"] else BORDA)
        icone_favoritos, texto_favoritos = favoritos_chip.content.controls
        icone_favoritos.color = TEXTO_SUAVE
        texto_favoritos.color = TEXTO

    def clicar_filtro(e):
        categoria = e.control.data
        estado_busca["filtro_ativo"] = (
            None if estado_busca["filtro_ativo"] == categoria else categoria
        )
        atualizar_visual_filtros()
        atualizar_lista()

    def clicar_livre_hoje(e):
        estado_busca["livre_hoje"] = not estado_busca["livre_hoje"]
        atualizar_visual_filtros()
        atualizar_lista()

    def clicar_comodidade(e):
        nome = e.control.data
        if nome in estado_busca["comodidades"]:
            estado_busca["comodidades"].remove(nome)
        else:
            estado_busca["comodidades"].add(nome)
        atualizar_visual_filtros()
        atualizar_lista()

    def alternar_favorito_home(e, quadra_id):
        alternar_favorito(sessao_usuario["id"], quadra_id)
        atualizar_lista()

    def ao_digitar(e):
        estado_busca["texto"] = (e.control.value or "").casefold()
        atualizar_lista()

    def ao_filtrar_horario(e):
        estado_busca["hora_hoje"] = e.control.value or ""
        atualizar_lista()

    def ao_ordenar(e):
        estado_busca["ordem"] = e.control.value or "relevancia"
        atualizar_lista()

    def clicar_so_favoritas(e):
        estado_busca["so_favoritas"] = not estado_busca["so_favoritas"]
        atualizar_visual_filtros()
        atualizar_lista()

    def limpar_filtros(e=None):
        estado_busca.update(
            {
                "texto": "",
                "filtro_ativo": None,
                "ordem": "relevancia",
                "livre_hoje": False,
                "hora_hoje": "",
                "comodidades": set(),
                "so_favoritas": False,
            }
        )
        campo_busca.value = ""
        ordenar_por.value = "relevancia"
        horario_hoje.value = ""
        atualizar_visual_filtros()
        atualizar_lista()

    campo_busca = ft.TextField(
        label="Buscar quadra, bairro ou esporte",
        value=estado_busca["texto"],
        prefix_icon=ft.Icons.SEARCH,
        text_size=TAMANHO_TEXTO,
        border_radius=RAIO_CONTROLE,
        bgcolor=SUPERFICIE,
        border_color=BORDA,
        focused_border_color=LARANJA,
        on_change=ao_digitar,
    )

    chips_categoria = [
        ft.Container(
            content=ft.Row(
                [
                    ft.Icon(ICONES_CATEGORIA[nome], color=TEXTO_SUAVE, size=18),
                    ft.Text(nome, color=TEXTO, weight="bold", size=TAMANHO_LEGENDA),
                ],
                spacing=ESPACAMENTO_1,
                tight=True,
            ),
            data=nome,
            bgcolor=SUPERFICIE_ELEVADA,
            border=ft.Border.all(1, BORDA),
            border_radius=RAIO_CHIP,
            padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
            height=AREA_TOQUE,
            on_click=clicar_filtro,
        )
        for nome in ICONES_CATEGORIA
    ]
    livre_hoje_chip = ft.Container(
        content=ft.Row(
            [
                ft.Icon(ft.Icons.EVENT_AVAILABLE, color=VERDE, size=18),
                ft.Text("Livre hoje", color=TEXTO, weight="bold", size=TAMANHO_LEGENDA),
            ],
            spacing=ESPACAMENTO_1,
            tight=True,
        ),
        bgcolor=SUPERFICIE_ELEVADA,
        border=ft.Border.all(1, BORDA),
        border_radius=RAIO_CHIP,
        padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
        height=AREA_TOQUE,
        on_click=clicar_livre_hoje,
    )
    filtros_rapidos = ft.Row(
        [*chips_categoria, livre_hoje_chip],
        scroll=ft.ScrollMode.AUTO,
        spacing=ESPACAMENTO_1,
    )

    chips_comodidades = [
        ft.Container(
            content=ft.Text(nome, color=TEXTO, weight="bold", size=TAMANHO_LEGENDA),
            data=nome,
            bgcolor=SUPERFICIE_ELEVADA,
            border=ft.Border.all(1, BORDA),
            border_radius=RAIO_CHIP,
            padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
            height=AREA_TOQUE,
            on_click=clicar_comodidade,
        )
        for nome in COMODIDADES_DISPONIVEIS
    ]
    favoritos_chip = ft.Container(
        content=ft.Row(
            [
                ft.Icon(ft.Icons.FAVORITE, color=TEXTO_SUAVE, size=18),
                ft.Text("Só favoritas", color=TEXTO, weight="bold", size=TAMANHO_LEGENDA),
            ],
            spacing=ESPACAMENTO_1,
            tight=True,
        ),
        bgcolor=SUPERFICIE_ELEVADA,
        border=ft.Border.all(1, BORDA),
        border_radius=RAIO_CHIP,
        padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
        height=AREA_TOQUE,
        on_click=clicar_so_favoritas,
    )
    horario_hoje = ft.Dropdown(
        label="Horário livre hoje às...",
        value=estado_busca["hora_hoje"],
        width=240,
        options=[
            ft.DropdownOption(key="", text="Qualquer horário"),
            *[
                ft.DropdownOption(key=hora, text=hora)
                for hora in ("18:00", "19:00", "20:00", "21:00")
            ],
        ],
        on_select=ao_filtrar_horario,
    )
    ordenar_por = ft.Dropdown(
        label="Ordenar por",
        value=estado_busca["ordem"],
        width=240,
        options=[
            ft.DropdownOption(key="relevancia", text="Relevância"),
            ft.DropdownOption(key="menor_preco", text="Menor preço"),
            ft.DropdownOption(key="maior_preco", text="Maior preço"),
            ft.DropdownOption(key="mais_bem_avaliadas", text="Mais bem avaliadas"),
            ft.DropdownOption(key="disponivel_agora", text="Disponível agora"),
        ],
        on_select=ao_ordenar,
    )
    filtros_avancados = ft.ExpansionTile(
        title=ft.Text("Mais filtros", size=TAMANHO_TEXTO, color=TEXTO),
        leading=ft.Icons.TUNE,
        controls=[
            ft.Column(
                [
                    ft.Row(
                        [favoritos_chip, horario_hoje, ordenar_por],
                        wrap=True,
                        run_spacing=ESPACAMENTO_1,
                        spacing=ESPACAMENTO_1,
                    ),
                    ft.Text("Comodidades", size=TAMANHO_LEGENDA, color=TEXTO_SUAVE),
                    ft.Row(
                        chips_comodidades,
                        wrap=True,
                        run_spacing=ESPACAMENTO_1,
                        spacing=ESPACAMENTO_1,
                    ),
                ],
                spacing=ESPACAMENTO_2,
                horizontal_alignment=ft.CrossAxisAlignment.START,
            )
        ],
        expanded=False,
        bgcolor=SUPERFICIE,
        collapsed_bgcolor=SUPERFICIE,
        text_color=TEXTO,
        icon_color=TEXTO_SUAVE,
        collapsed_text_color=TEXTO,
        collapsed_icon_color=TEXTO_SUAVE,
        tile_padding=ESPACAMENTO_2,
        controls_padding=ESPACAMENTO_2,
    )

    linha_livres_agora = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=ESPACAMENTO_2)
    linha_mais_avaliadas = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=ESPACAMENTO_2)
    linha_jogue_de_novo = ft.Row(scroll=ft.ScrollMode.AUTO, spacing=ESPACAMENTO_2)
    grade_quadras = ft.ResponsiveRow(
        columns={"xs": 12, "md": 12},
        spacing=ESPACAMENTO_2,
        run_spacing=ESPACAMENTO_2,
    )
    contador_resultados = ft.Text("0 quadras encontradas", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA)
    botao_limpar = ft.TextButton(
        "Limpar filtros",
        icon=ft.Icons.CLEAR_ALL,
        height=AREA_TOQUE,
        on_click=limpar_filtros,
    )

    favoritos_ids_atual = set()

    def criar_card_horizontal(quadra, horarios=None, rebook_hora=None):
        return cartao_quadra(
            ctx,
            quadra,
            proximos_horarios=horarios,
            favorita=quadra["id"] in favoritos_ids_atual,
            on_favorito=alternar_favorito_home,
            largura=276,
            rebook_hora=rebook_hora,
        )

    def atualizar_lista():
        quadras_banco = ctx.recarregar_quadras()
        ids_quadras = [quadra["id"] for quadra in quadras_banco]
        favoritos_ids = set(listar_favoritos_ids(sessao_usuario["id"]))
        favoritos_ids_atual.clear()
        favoritos_ids_atual.update(favoritos_ids)
        agora = agora_local()
        proximos_horarios = listar_proximos_horarios_livres_todas(
            ids_quadras,
            limite=3,
            agora=agora,
        )

        em_ate_tres_horas = agora + timedelta(hours=3)
        quadras_livres_agora = []
        for quadra in quadras_banco:
            horarios = proximos_horarios.get(quadra["id"], [])
            dentro_da_janela = []
            for item in horarios:
                inicio = _inicio_slot(item["data"], item["hora"], agora.tzinfo)
                if inicio and inicio <= em_ate_tres_horas:
                    dentro_da_janela.append(item)
            if dentro_da_janela:
                quadras_livres_agora.append((quadra, dentro_da_janela))
        linha_livres_agora.controls.clear()
        if quadras_livres_agora:
            for quadra, horarios in quadras_livres_agora:
                linha_livres_agora.controls.append(
                    criar_card_horizontal(quadra, horarios=horarios)
                )
        else:
            linha_livres_agora.controls.append(
                ft.Container(
                    width=300,
                    content=estado_vazio(
                        ft.Icons.SCHEDULE,
                        "Sem horários nas próximas 3 horas",
                        "Confira outros horários livres na lista completa.",
                    ),
                )
            )

        quadras_avaliadas = sorted(
            (quadra for quadra in quadras_banco if _nota_media(quadra) > 0),
            key=lambda item: (_nota_media(item), item.get("estrelas", 0)),
            reverse=True,
        )[:5]
        linha_mais_avaliadas.controls.clear()
        if quadras_avaliadas:
            for quadra in quadras_avaliadas:
                linha_mais_avaliadas.controls.append(
                    criar_card_horizontal(
                        quadra,
                        horarios=proximos_horarios.get(quadra["id"], []),
                    )
                )
        else:
            linha_mais_avaliadas.controls.append(
                ft.Container(
                    width=300,
                    content=estado_vazio(
                        ft.Icons.STAR_BORDER,
                        "Ainda não há avaliações",
                        "As quadras mais bem avaliadas aparecerão aqui.",
                    ),
                )
            )

        linha_jogue_de_novo.controls.clear()
        ultimas_quadras = (
            listar_ultimas_quadras_reservadas(sessao_usuario["id"], 3)
            if sessao_usuario["tipo"] == "jogador"
            else []
        )
        if ultimas_quadras:
            quadras_por_id = {quadra["id"]: quadra for quadra in quadras_banco}
            for reserva_anterior in ultimas_quadras:
                quadra_base = quadras_por_id.get(reserva_anterior["id"])
                if quadra_base is None:
                    continue
                quadra = {**quadra_base, "ultima_hora": reserva_anterior.get("ultima_hora")}
                linha_jogue_de_novo.controls.append(
                    criar_card_horizontal(
                        quadra,
                        horarios=proximos_horarios.get(quadra["id"], []),
                        rebook_hora=quadra.get("ultima_hora"),
                    )
                )
            secao_jogue_de_novo.visible = bool(linha_jogue_de_novo.controls)
        else:
            secao_jogue_de_novo.visible = False

        grade_quadras.controls.clear()
        if not quadras_banco:
            contador_resultados.value = "0 quadras encontradas"
            grade_quadras.controls.append(
                ft.Container(
                    col=12,
                    content=estado_vazio(
                        ft.Icons.SEARCH_OFF,
                        "Nenhuma quadra cadastrada",
                        "Novas opções aparecerão aqui quando forem adicionadas.",
                        "Cadastrar quadra" if sessao_usuario["tipo"] == "gestor" else "Atualizar lista",
                        (lambda e: navegar("/cadastrar"))
                        if sessao_usuario["tipo"] == "gestor"
                        else (lambda e: atualizar_lista()),
                    ),
                )
            )
            page.update()
            return

        hoje = agora.date().isoformat()

        def tem_slot_livre(quadra, horario=None):
            for dia in quadra.get("grade_horarios", []):
                if dia["data"] != hoje:
                    continue
                for slot in dia["slots"]:
                    if not slot.get("livre") or (horario and slot["hora"] != horario):
                        continue
                    try:
                        inicio = datetime.strptime(
                            f"{dia['data']} {slot['hora']}", "%Y-%m-%d %H:%M"
                        ).replace(tzinfo=agora.tzinfo)
                    except ValueError:
                        continue
                    if inicio > agora:
                        return True
            return False

        quadras_filtradas = []
        for quadra in quadras_banco:
            if (
                estado_busca["filtro_ativo"]
                and estado_busca["filtro_ativo"] not in quadra["categorias"]
            ):
                continue
            if not estado_busca["comodidades"].issubset(set(quadra.get("comodidades", []))):
                continue
            if estado_busca["so_favoritas"] and quadra["id"] not in favoritos_ids:
                continue
            if estado_busca["livre_hoje"] and not tem_slot_livre(quadra):
                continue
            if estado_busca["hora_hoje"] and not tem_slot_livre(
                quadra, estado_busca["hora_hoje"]
            ):
                continue
            termos = " ".join(
                [
                    quadra["nome"],
                    quadra["endereco"],
                    *quadra["categorias"],
                    *quadra.get("comodidades", []),
                ]
            ).casefold()
            if estado_busca["texto"] and estado_busca["texto"] not in termos:
                continue
            quadras_filtradas.append(quadra)

        if estado_busca["ordem"] == "menor_preco":
            quadras_filtradas.sort(key=lambda item: item["preco_hora"])
        elif estado_busca["ordem"] == "maior_preco":
            quadras_filtradas.sort(key=lambda item: item["preco_hora"], reverse=True)
        elif estado_busca["ordem"] == "mais_bem_avaliadas":
            quadras_filtradas.sort(
                key=lambda item: (_nota_media(item), item.get("estrelas", 0)),
                reverse=True,
            )
        elif estado_busca["ordem"] == "disponivel_agora":
            def proximo_horario_livre(quadra):
                horarios_futuros = [
                    inicio
                    for dia in quadra.get("grade_horarios", [])
                    for slot in dia["slots"]
                    if slot.get("livre")
                    if (inicio := _inicio_slot(dia["data"], slot["hora"], agora.tzinfo))
                    and inicio > agora
                ]
                return min(horarios_futuros) if horarios_futuros else datetime.max.replace(tzinfo=agora.tzinfo)

            quadras_filtradas.sort(key=proximo_horario_livre)

        contador_resultados.value = f"{len(quadras_filtradas)} quadras encontradas"
        for quadra in quadras_filtradas:
            grade_quadras.controls.append(
                ft.Container(
                    col={"xs": 12, "md": 6},
                    content=cartao_quadra(
                        ctx,
                        quadra,
                        proximos_horarios=proximos_horarios.get(quadra["id"], []),
                        favorita=quadra["id"] in favoritos_ids,
                        on_favorito=alternar_favorito_home,
                    ),
                )
            )
        if not quadras_filtradas:
            grade_quadras.controls.append(
                ft.Container(
                    col=12,
                    content=estado_vazio(
                        ft.Icons.SEARCH_OFF,
                        "Nenhuma quadra favorita ainda" if estado_busca["so_favoritas"] else "Nenhuma quadra encontrada",
                        "Nenhuma quadra favorita ainda." if estado_busca["so_favoritas"] else "Ajuste os filtros para ver mais opções.",
                        "Limpar filtros",
                        limpar_filtros,
                    ),
                )
            )
        page.update()

    def titulo_secao(rotulo, icone, cor=TEXTO_SUAVE):
        return ft.Row(
            [
                ft.Icon(icone, color=cor, size=22),
                ft.Text(rotulo, size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
            ],
            spacing=ESPACAMENTO_1,
        )

    secao_livres_agora = ft.Column(
        [titulo_secao("Livres agora", ft.Icons.SCHEDULE, VERDE), linha_livres_agora],
        spacing=ESPACAMENTO_2,
    )
    secao_mais_avaliadas = ft.Column(
        [titulo_secao("Mais bem avaliadas", ft.Icons.STAR), linha_mais_avaliadas],
        spacing=ESPACAMENTO_2,
    )
    secao_jogue_de_novo = ft.Column(
        [titulo_secao("Jogue de novo", ft.Icons.REPLAY), linha_jogue_de_novo],
        spacing=ESPACAMENTO_2,
        visible=False,
    )

    nome = sessao_usuario.get("nome_exibicao") or sessao_usuario.get("usuario") or "jogador"
    atualizar_visual_filtros()

    for linha in (linha_livres_agora, linha_mais_avaliadas):
        linha.controls.extend(skeleton_cartao(largura=276) for _ in range(2))
    grade_quadras.controls.extend(
        ft.Container(col={"xs": 12, "md": 6}, content=skeleton_cartao())
        for _ in range(4)
    )

    view = ft.View(
        [
            ft.AppBar(
                title=ft.Text("Quadra Search"),
                bgcolor=ft.Colors.TRANSPARENT,
                actions=ctx.acoes_appbar(),
            ),
            ft.Container(
                max_width=1120,
                alignment=ft.Alignment(0, 0),
                content=ft.Column(
                    [
                        ft.Text(f"Olá, {nome} · Lages", size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
                        campo_busca,
                        filtros_rapidos,
                        secao_livres_agora,
                        secao_mais_avaliadas,
                        secao_jogue_de_novo,
                        ft.Row(
                            [
                                ft.Text("Todas as quadras", size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
                                ft.Row(
                                    [contador_resultados, botao_limpar],
                                    spacing=ESPACAMENTO_1,
                                    wrap=True,
                                ),
                            ],
                            alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            wrap=True,
                            run_spacing=ESPACAMENTO_1,
                        ),
                        filtros_avancados,
                        grade_quadras,
                    ],
                    spacing=ESPACAMENTO_3,
                ),
            ),
        ],
        route="/home",
        scroll=ft.ScrollMode.AUTO,
        padding=ESPACAMENTO_2,
        spacing=ESPACAMENTO_2,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )

    async def carregar_home():
        await asyncio.sleep(0.05)
        if page.route != "/home":
            return
        try:
            await asyncio.to_thread(renovar_grade_horarios)
        except sqlite3.Error:
            page.snack_bar = ft.SnackBar(ft.Text("Não foi possível atualizar os horários agora."))
            page.snack_bar.open = True
        atualizar_lista()

    page.run_task(carregar_home)
    return view

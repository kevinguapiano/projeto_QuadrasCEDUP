"""Home: descoberta rápida de quadras, horários e filtros de busca."""

import asyncio
import sqlite3
from datetime import datetime, timedelta

import flet as ft

from database import (
    agora_local,
    alternar_favorito,
    inicio_horario,
    listar_favoritos_ids,
    listar_proximos_horarios_livres_todas,
    listar_quadras,
    listar_ultimas_quadras_reservadas,
    renovar_grade_horarios,
)
from ui.componentes import cartao_quadra, chip_filtro, estado_vazio, marcar_chip, skeleton_cartao
from ui.tema import (
    AREA_TOQUE,
    BORDA,
    COMODIDADES_DISPONIVEIS,
    ESPACAMENTO_1,
    ESPACAMENTO_2,
    ESPACAMENTO_3,
    FUNDO,
    LARANJA,
    RAIO_CONTROLE,
    SUPERFICIE,
    TAMANHO_LEGENDA,
    TAMANHO_TEXTO,
    TAMANHO_TITULO_CARTAO,
    TAMANHO_TITULO_TELA,
    TEXTO,
    TEXTO_SUAVE,
    VERDE,
)


ICONES_CATEGORIA = {
    "Sintético": ft.Icons.SPORTS_SOCCER,
    "Salão": ft.Icons.SPORTS_HANDBALL,
    "Areia": ft.Icons.BEACH_ACCESS,
    "Espaço Gourmet": ft.Icons.OUTDOOR_GRILL,
}


def _nota(quadra):
    return (quadra.get("nota_media") or 0.0, quadra.get("total_avaliacoes") or 0)


def construir_tela_home(ctx):
    page = ctx.page
    sessao_usuario = ctx.sessao_usuario
    estado_busca = ctx.estado_busca
    navegar = ctx.navegar

    def atualizar_visual_filtros():
        for chip in chips_categoria:
            marcar_chip(chip, chip.data == estado_busca["filtro_ativo"])
        marcar_chip(livre_hoje_chip, estado_busca["livre_hoje"], VERDE)
        for chip in chips_comodidades:
            marcar_chip(chip, chip.data in estado_busca["comodidades"])
        marcar_chip(favoritos_chip, estado_busca["so_favoritas"])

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
        if alternar_favorito(sessao_usuario["id"], quadra_id):
            dados["favoritos"].add(quadra_id)
        else:
            dados["favoritos"].discard(quadra_id)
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
        chip_filtro(nome, clicar_filtro, icone) for nome, icone in ICONES_CATEGORIA.items()
    ]
    livre_hoje_chip = chip_filtro("Livre hoje", clicar_livre_hoje, ft.Icons.EVENT_AVAILABLE)
    livre_hoje_chip.content.controls[0].color = VERDE
    filtros_rapidos = ft.Row(
        [*chips_categoria, livre_hoje_chip],
        scroll=ft.ScrollMode.AUTO,
        spacing=ESPACAMENTO_1,
    )
    chips_comodidades = [chip_filtro(nome, clicar_comodidade) for nome in COMODIDADES_DISPONIVEIS]
    favoritos_chip = chip_filtro("Só favoritas", clicar_so_favoritas, ft.Icons.FAVORITE)
    horario_hoje = ft.Dropdown(
        label="Horário livre hoje às...",
        value=estado_busca["hora_hoje"],
        width=240,
        options=[
            ft.DropdownOption(key="", text="Qualquer horário"),
            *[
                ft.DropdownOption(key=hora, text=hora)
                for hora in (f"{h:02d}:00" for h in range(6, 24))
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

    # Dados lidos do banco uma vez por carregamento; filtros e busca trabalham na memória.
    dados = {"quadras": [], "favoritos": set(), "proximos": {}, "ultimas": [], "agora": agora_local()}

    def criar_card(quadra, largura=None, rebook_hora=None):
        return cartao_quadra(
            ctx,
            quadra,
            proximos_horarios=dados["proximos"].get(quadra["id"], []),
            favorita=quadra["id"] in dados["favoritos"],
            on_favorito=alternar_favorito_home,
            largura=largura,
            rebook_hora=rebook_hora,
        )

    def preencher_linha(linha, quadras, vazio):
        linha.controls.clear()
        if quadras:
            linha.controls.extend(criar_card(quadra, largura=276) for quadra in quadras)
        else:
            linha.controls.append(ft.Container(width=300, content=estado_vazio(*vazio)))

    def tem_slot_livre_hoje(quadra, horario=None):
        hoje = dados["agora"].date().isoformat()
        return any(
            slot["livre"] and (not horario or slot["hora"] == horario)
            for dia in quadra.get("grade_horarios", [])
            if dia["data"] == hoje
            for slot in dia["slots"]
        )

    def proximo_horario_livre(quadra):
        inicios = [
            inicio_horario(dia["data"], slot["hora"])
            for dia in quadra.get("grade_horarios", [])
            for slot in dia["slots"]
            if slot["livre"]
        ]
        return min(inicios) if inicios else datetime.max.replace(tzinfo=dados["agora"].tzinfo)

    def passa_nos_filtros(quadra):
        if estado_busca["filtro_ativo"] and estado_busca["filtro_ativo"] not in quadra["categorias"]:
            return False
        if not estado_busca["comodidades"].issubset(quadra.get("comodidades", [])):
            return False
        if estado_busca["so_favoritas"] and quadra["id"] not in dados["favoritos"]:
            return False
        if estado_busca["livre_hoje"] and not tem_slot_livre_hoje(quadra):
            return False
        if estado_busca["hora_hoje"] and not tem_slot_livre_hoje(quadra, estado_busca["hora_hoje"]):
            return False
        termos = " ".join(
            [quadra["nome"], quadra["endereco"], *quadra["categorias"], *quadra.get("comodidades", [])]
        ).casefold()
        return estado_busca["texto"] in termos

    ORDENACOES = {
        "menor_preco": (lambda item: item["preco_hora"], False),
        "maior_preco": (lambda item: item["preco_hora"], True),
        "mais_bem_avaliadas": (_nota, True),
        "disponivel_agora": (proximo_horario_livre, False),
    }

    def atualizar_lista():
        quadras_banco = dados["quadras"]
        agora = dados["agora"]

        em_ate_tres_horas = agora + timedelta(hours=3)
        livres_agora = [
            quadra for quadra in quadras_banco
            if any(
                (inicio := inicio_horario(item["data"], item["hora"])) and inicio <= em_ate_tres_horas
                for item in dados["proximos"].get(quadra["id"], [])
            )
        ]
        preencher_linha(
            linha_livres_agora,
            livres_agora,
            (ft.Icons.SCHEDULE, "Sem horários nas próximas 3 horas",
             "Confira outros horários livres na lista completa."),
        )
        preencher_linha(
            linha_mais_avaliadas,
            sorted((q for q in quadras_banco if q.get("total_avaliacoes")), key=_nota, reverse=True)[:5],
            (ft.Icons.STAR_BORDER, "Ainda não há avaliações",
             "As quadras mais bem avaliadas aparecerão aqui."),
        )

        linha_jogue_de_novo.controls.clear()
        quadras_por_id = {quadra["id"]: quadra for quadra in quadras_banco}
        for anterior in dados["ultimas"]:
            if anterior["id"] in quadras_por_id:
                linha_jogue_de_novo.controls.append(
                    criar_card(quadras_por_id[anterior["id"]], largura=276, rebook_hora=anterior.get("ultima_hora"))
                )
        secao_jogue_de_novo.visible = bool(linha_jogue_de_novo.controls)

        grade_quadras.controls.clear()
        if not quadras_banco:
            contador_resultados.value = "0 quadras encontradas"
            gestor = sessao_usuario["tipo"] == "gestor"
            grade_quadras.controls.append(
                ft.Container(
                    col=12,
                    content=estado_vazio(
                        ft.Icons.SEARCH_OFF,
                        "Nenhuma quadra cadastrada",
                        "Novas opções aparecerão aqui quando forem adicionadas.",
                        "Cadastrar quadra" if gestor else "Atualizar lista",
                        (lambda e: navegar("/cadastrar")) if gestor else (lambda e: page.run_task(carregar_home)),
                    ),
                )
            )
            page.update()
            return

        quadras_filtradas = [quadra for quadra in quadras_banco if passa_nos_filtros(quadra)]
        if estado_busca["ordem"] in ORDENACOES:
            chave, reverso = ORDENACOES[estado_busca["ordem"]]
            quadras_filtradas.sort(key=chave, reverse=reverso)

        contador_resultados.value = f"{len(quadras_filtradas)} quadras encontradas"
        grade_quadras.controls.extend(
            ft.Container(col={"xs": 12, "md": 6}, content=criar_card(quadra))
            for quadra in quadras_filtradas
        )
        if not quadras_filtradas:
            so_favoritas = estado_busca["so_favoritas"]
            grade_quadras.controls.append(
                ft.Container(
                    col=12,
                    content=estado_vazio(
                        ft.Icons.SEARCH_OFF,
                        "Nenhuma quadra favorita ainda" if so_favoritas else "Nenhuma quadra encontrada",
                        "Toque no coração de uma quadra para salvá-la." if so_favoritas
                        else "Ajuste os filtros para ver mais opções.",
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

    geracao = ctx.geracao_carregamento

    def ler_banco():
        renovar_grade_horarios()  # Só faz o trabalho pesado uma vez por dia.
        agora = agora_local()
        # Gestor só enxerga as próprias quadras; jogador vê todas.
        quadras = listar_quadras(owner_id=None if sessao_usuario["tipo"] == "jogador" else sessao_usuario["id"])
        return {
            "quadras": quadras,
            "favoritos": set(listar_favoritos_ids(sessao_usuario["id"])),
            "proximos": listar_proximos_horarios_livres_todas(
                [quadra["id"] for quadra in quadras], limite=3, agora=agora
            ),
            "ultimas": listar_ultimas_quadras_reservadas(sessao_usuario["id"], 3)
            if sessao_usuario["tipo"] == "jogador" else [],
            "agora": agora,
        }

    async def carregar_home():
        await asyncio.sleep(0.05)
        if page.route != "/home" or geracao != ctx.geracao_carregamento:
            return
        try:
            dados.update(await asyncio.to_thread(ler_banco))
        except sqlite3.Error:
            ctx.avisar("Não foi possível carregar as quadras agora.")
            return
        ctx.quadras = dados["quadras"]
        atualizar_lista()

    page.run_task(carregar_home)
    return view

"""Componentes visuais e formatadores reutilizados pelas telas."""

import asyncio
import urllib.parse
from datetime import datetime, timedelta, timezone

import flet as ft

from database import FUSO_LOCAL, agora_local

from ui.tema import (
    BORDA,
    COMODIDADES_DISPONIVEIS,
    AMBAR,
    ESPACAMENTO_2,
    ICONES_COMODIDADES,
    INDISPONIVEL,
    LARANJA,
    SUPERFICIE,
    TEXTO,
    TEXTO_ESCURO,
    ESPACAMENTO_1,
    VERDE,
    TAMANHO_TEXTO,
    TAMANHO_TITULO_CARTAO,
    TAMANHO_LEGENDA,
    AREA_TOQUE,
    RAIO_CARTAO,
    RAIO_CHIP,
    RAIO_CONTROLE,
    SUPERFICIE_ELEVADA,
    VERDE_ESCURO,
    TEXTO_SUAVE,
    VERMELHO_SUAVE,
)


def botao_principal(rotulo, on_click, icone=None, largura=210, cor=LARANJA):
    return ft.FilledButton(
        content=rotulo,
        icon=icone,
        on_click=on_click,
        width=largura,
        height=AREA_TOQUE,
        bgcolor=cor,
        color=TEXTO_ESCURO,
    )


def cartao(content, padding=16, **kwargs):
    return ft.Container(
        content=content,
        padding=padding,
        bgcolor=SUPERFICIE,
        border=ft.Border.all(1, BORDA),
        border_radius=RAIO_CARTAO,
        **kwargs,
    )


def _extrair_bairro(endereco):
    partes = [parte.strip() for parte in (endereco or "").split(",") if parte.strip()]
    if len(partes) >= 2:
        bairro = partes[-2]
        if bairro.casefold().startswith("bairro "):
            bairro = bairro[7:].strip()
        return bairro
    return "Lages"


def cartao_quadra(
    ctx,
    quadra,
    proximos_horarios=None,
    favorita=False,
    on_favorito=None,
    largura=None,
    rebook_hora=None,
):
    """Vitrine clicável de quadra, com favorito e seleção direta de horário."""
    proximos_horarios = list(proximos_horarios or [])[:3]
    estado_favorito = {"ativo": bool(favorita)}
    estado_clique = {"secundario": False}

    async def limpar_sinal_clique():
        await asyncio.sleep(0.12)
        estado_clique["secundario"] = False

    def sinalizar_clique_secundario():
        estado_clique["secundario"] = True
        ctx.page.run_task(limpar_sinal_clique)

    def abrir_detalhes(e):
        if estado_clique["secundario"]:
            estado_clique["secundario"] = False
            return
        ctx.navegar(f"/quadra/{quadra['id']}")

    def alternar(e):
        sinalizar_clique_secundario()
        if on_favorito:
            estado_favorito["ativo"] = not estado_favorito["ativo"]
        else:
            from database import alternar_favorito

            estado_favorito["ativo"] = alternar_favorito(
                ctx.sessao_usuario["id"], quadra["id"]
            )
        botao_favorito.icon = (
            ft.Icons.FAVORITE if estado_favorito["ativo"] else ft.Icons.FAVORITE_BORDER
        )
        botao_favorito.icon_color = TEXTO if estado_favorito["ativo"] else TEXTO_SUAVE
        botao_favorito.tooltip = (
            "Remover dos favoritos" if estado_favorito["ativo"] else "Adicionar aos favoritos"
        )
        if on_favorito:
            on_favorito(e, quadra["id"])
            return
        ctx.page.update()

    def selecionar_horario(e, horario):
        sinalizar_clique_secundario()
        ctx.abrir_quadra(quadra["id"], hora=horario["hora"], data=horario["data"])

    def reservar_novamente(e):
        sinalizar_clique_secundario()
        ctx.abrir_quadra(quadra["id"], hora=rebook_hora)

    imagem = (
        ft.Image(
            src=miniatura(quadra.get("foto_url", "")),
            fit=ft.BoxFit.COVER,
            error_content=ft.Icon(ft.Icons.SPORTS_SOCCER, color=TEXTO_SUAVE, size=48),
            expand=True,
        )
        if quadra.get("foto_url")
            else ft.Icon(ft.Icons.SPORTS_SOCCER, color=TEXTO_SUAVE, size=48)
    )
    botao_favorito = ft.IconButton(
        icon=ft.Icons.FAVORITE if estado_favorito["ativo"] else ft.Icons.FAVORITE_BORDER,
        icon_color=TEXTO if estado_favorito["ativo"] else TEXTO_SUAVE,
        tooltip="Remover dos favoritos" if estado_favorito["ativo"] else "Adicionar aos favoritos",
        width=AREA_TOQUE,
        height=AREA_TOQUE,
        on_click=alternar,
    )
    acoes_foto = [
        ft.Container(
            content=botao_favorito,
            bgcolor="#AA121212",
            border_radius=RAIO_CARTAO,
            right=8,
            top=8,
        )
    ]
    if (
        ctx.sessao_usuario.get("tipo") == "gestor"
        and quadra.get("owner_id") == ctx.sessao_usuario.get("id")
    ):
        botao_excluir = ft.IconButton(
            icon=ft.Icons.DELETE_OUTLINE,
            icon_color=VERMELHO_SUAVE,
            tooltip="Excluir quadra",
            width=AREA_TOQUE,
            height=AREA_TOQUE,
            on_click=lambda e: (sinalizar_clique_secundario(), ctx.excluir_quadra(quadra["id"], quadra["nome"])),
        )
        acoes_foto.append(
            ft.Container(
                content=botao_excluir,
                bgcolor="#AA121212",
                border_radius=RAIO_CARTAO,
                right=8,
                top=56,
            )
        )
    foto_com_favorito = ft.Stack(
        controls=[
            ft.Container(
                content=imagem,
                bgcolor=SUPERFICIE_ELEVADA,
                # Sem alignment a foto é obrigada a ocupar o cartão inteiro (o COVER recorta).
                alignment=None if quadra.get("foto_url") else ft.Alignment(0, 0),
                left=0,
                top=0,
                right=0,
                bottom=0,
            ),
            *acoes_foto,
        ],
        width=largura,
        height=140,
        fit=ft.StackFit.EXPAND,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
    )

    nota = str(quadra.get("nota") or "0,0")
    quantidade_avaliacoes = int(quadra.get("total_avaliacoes") or 0)
    avaliacao = (
        ft.Text(
            f"★ {nota} ({quantidade_avaliacoes})",
            color=TEXTO_SUAVE,
            size=TAMANHO_LEGENDA,
            weight="bold",
        )
        if quantidade_avaliacoes
        else ft.Text("Novo", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, weight="bold")
    )
    titulo = ft.Row(
        [
            ft.Text(
                quadra["nome"],
                color=TEXTO,
                size=TAMANHO_TITULO_CARTAO,
                weight="bold",
                max_lines=1,
                expand=True,
            ),
            avaliacao,
        ],
        spacing=ESPACAMENTO_2,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    categorias = " · ".join(quadra.get("categorias", []))
    bairro = _extrair_bairro(quadra.get("endereco", ""))
    linha_secundaria = ft.Row(
        [
            ft.Text(
                f"{categorias} · {bairro}",
                color=TEXTO_SUAVE,
                size=TAMANHO_LEGENDA,
                max_lines=2,
                expand=True,
            ),
            ft.Text(
                f"{formatar_preco(quadra['preco_hora'])}/h",
                color=LARANJA,
                size=TAMANHO_LEGENDA,
                weight="bold",
            ),
        ],
        spacing=ESPACAMENTO_2,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    selo = selo_confirmacao(quadra.get("confirmacao_automatica"))

    comodidades = ft.Row(
        [
            ft.Icon(ICONES_COMODIDADES[nome], color=TEXTO_SUAVE, size=18, tooltip=nome)
            for nome in quadra.get("comodidades", [])[:3]
            if nome in ICONES_COMODIDADES
        ],
        spacing=ESPACAMENTO_2,
    )
    controles_horario = (
            [
                ft.Container(
                    content=ft.Text(
                        horario["hora"],
                        color=TEXTO_ESCURO,
                        size=TAMANHO_LEGENDA,
                        weight="bold",
                    ),
                    bgcolor=VERDE,
                    border_radius=RAIO_CHIP,
                    width=72,
                    height=AREA_TOQUE,
                    alignment=ft.Alignment(0, 0),
                    tooltip=f"Reservar às {horario['hora']}",
                    on_click=lambda e, item=horario: selecionar_horario(e, item),
                )
                for horario in proximos_horarios
            ]
            if proximos_horarios
            else [
                ft.Container(
                    content=ft.Text("Sem horários hoje", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                    bgcolor=INDISPONIVEL,
                    border=ft.Border.all(1, BORDA),
                    border_radius=RAIO_CHIP,
                    padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=12),
                )
            ]
        )
    if rebook_hora:
        controles_horario.append(
            ft.OutlinedButton(
                "Reservar de novo",
                icon=ft.Icons.REPLAY,
                height=AREA_TOQUE,
                on_click=reservar_novamente,
            )
        )
    chips_horario = ft.Row(
        controls=controles_horario,
        spacing=ESPACAMENTO_1,
        wrap=True,
        run_spacing=ESPACAMENTO_1,
    )

    return ft.Container(
        width=largura,
        content=ft.Column(
            [
                foto_com_favorito,
                ft.Container(
                    content=ft.Column(
                        [titulo, linha_secundaria, selo, comodidades, chips_horario],
                        spacing=ESPACAMENTO_1,
                        horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
                    ),
                    padding=ESPACAMENTO_2,
                ),
            ],
            spacing=0,
            horizontal_alignment=ft.CrossAxisAlignment.STRETCH,
        ),
        bgcolor=SUPERFICIE,
        border=ft.Border.all(1, BORDA),
        border_radius=RAIO_CARTAO,
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
        on_click=abrir_detalhes,
    )


def campo_formulario(rotulo, **kwargs):
    return ft.TextField(
        label=rotulo,
        border_radius=RAIO_CONTROLE,
        bgcolor=SUPERFICIE,
        border_color=BORDA,
        focused_border_color=LARANJA,
        **kwargs,
    )


def formatar_preco(valor):
    return f"R$ {valor:.2f}".replace(".", ",")


def miniatura(url, largura=480):
    """Pede ao Unsplash uma versão menor da foto para os cartões (economiza dados no celular)."""
    if "images.unsplash.com" in (url or "") and "w=1200" in url:
        return url.replace("w=1200", f"w={largura}")
    return url


def exibir_data(data):
    try:
        return datetime.strptime(data, "%Y-%m-%d").strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return data


DIAS_CURTOS = ("Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom")


def rotulo_dia(data, separador=" "):
    """'Hoje', 'Amanhã' ou 'Seg 05/06' para uma data AAAA-MM-DD."""
    try:
        dia = datetime.strptime(data, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return exibir_data(data)
    hoje = agora_local().date()
    nome = {hoje: "Hoje", hoje + timedelta(days=1): "Amanhã"}.get(dia, DIAS_CURTOS[dia.weekday()])
    return f"{nome}{separador}{dia:%d/%m}"


def exibir_data_hora(valor_utc):
    """Converte o CURRENT_TIMESTAMP do SQLite (UTC) para 'dd/mm/aaaa às HH:MM' local."""
    try:
        instante = datetime.strptime(valor_utc, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return valor_utc or ""
    return instante.astimezone(FUSO_LOCAL).strftime("%d/%m/%Y às %H:%M")


def link_whatsapp(mensagem, telefone=""):
    """Link wa.me com mensagem; com telefone (DDD + número), abre a conversa direto."""
    numero = "".join(caractere for caractere in (telefone or "") if caractere.isdigit())
    if numero and not numero.startswith("55"):
        numero = "55" + numero
    return f"https://wa.me/{numero}?text={urllib.parse.quote(mensagem, safe='')}"


def numero_whatsapp(telefone):
    """Indica se o telefone tem dígitos suficientes para abrir uma conversa."""
    return len("".join(c for c in (telefone or "") if c.isdigit())) >= 10


def selo_confirmacao(automatica):
    automatica = bool(automatica)
    cor = VERDE if automatica else AMBAR
    return ft.Container(
        content=ft.Row(
            [
                ft.Icon(ft.Icons.CHECK_CIRCLE if automatica else ft.Icons.SCHEDULE, color=cor, size=16),
                ft.Text(
                    "Confirmação imediata" if automatica else "Sujeita à aprovação",
                    color=cor,
                    size=TAMANHO_LEGENDA,
                    weight="bold",
                ),
            ],
            spacing=ESPACAMENTO_1,
            tight=True,
        ),
        bgcolor=VERDE_ESCURO if automatica else SUPERFICIE_ELEVADA,
        border=ft.Border.all(1, cor),
        border_radius=RAIO_CONTROLE,
        padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_1, vertical=ESPACAMENTO_1),
    )


def chip_filtro(rotulo, ao_clicar, icone=None, dado=None):
    """Chip clicável dos filtros da Home; o destaque é aplicado por marcar_chip."""
    texto = ft.Text(rotulo, color=TEXTO, weight="bold", size=TAMANHO_LEGENDA)
    conteudo = (
        ft.Row([ft.Icon(icone, color=TEXTO_SUAVE, size=18), texto], spacing=ESPACAMENTO_1, tight=True)
        if icone
        else texto
    )
    return ft.Container(
        content=conteudo,
        data=dado if dado is not None else rotulo,
        bgcolor=SUPERFICIE_ELEVADA,
        border=ft.Border.all(1, BORDA),
        border_radius=RAIO_CHIP,
        padding=ft.Padding.symmetric(horizontal=ESPACAMENTO_2, vertical=ESPACAMENTO_1),
        height=AREA_TOQUE,
        on_click=ao_clicar,
    )


def marcar_chip(chip, ativo, cor_ativa=TEXTO_SUAVE):
    chip.border = ft.Border.all(1, cor_ativa if ativo else BORDA)


def tratar_erro(ctx, erro, mensagem_generica, destino=None):
    """Mostra a mensagem do ValueError (regra de negócio) ou uma genérica para outros erros."""
    mensagem = str(erro) if isinstance(erro, ValueError) and str(erro) else mensagem_generica
    if destino is None:
        ctx.avisar(mensagem)
    else:
        destino.value = mensagem
        ctx.page.update()


def criar_checkboxes_comodidades(selecionadas=()):
    selecionadas = set(selecionadas or ())
    return [
        ft.Checkbox(
            label=nome,
            value=nome in selecionadas,
            fill_color=TEXTO_SUAVE,
            check_color=TEXTO,
        )
        for nome in COMODIDADES_DISPONIVEIS
    ]


def listar_comodidades_selecionadas(checkboxes):
    return [checkbox.label for checkbox in checkboxes if checkbox.value]


def estado_vazio(
    icone, titulo, texto, rotulo_botao=None, ao_clicar=None
):
    """Cartão consistente para listas sem resultados, com ação opcional."""
    controles = [
        ft.Icon(icone, color=TEXTO_SUAVE, size=40),
        ft.Text(titulo, color=TEXTO, size=TAMANHO_TITULO_CARTAO, weight="bold", text_align=ft.TextAlign.CENTER),
        ft.Text(texto, color=TEXTO_SUAVE, size=TAMANHO_TEXTO, text_align=ft.TextAlign.CENTER),
    ]
    if rotulo_botao:
        controles.append(
            ft.OutlinedButton(
                rotulo_botao,
                icon=ft.Icons.ARROW_FORWARD,
                on_click=ao_clicar,
                height=AREA_TOQUE,
                disabled=ao_clicar is None,
            )
        )
    return cartao(
        ft.Column(
            controles,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=ESPACAMENTO_1,
            tight=True,
        ),
        padding=24,
    )


def skeleton_cartao(largura=None, altura=224):
    """Placeholder de cartão com retângulos neutros para estados de carregamento."""
    return ft.Container(
        width=largura,
        height=altura,
        padding=ESPACAMENTO_2,
        bgcolor=SUPERFICIE,
        border=ft.Border.all(1, BORDA),
        border_radius=RAIO_CARTAO,
        content=ft.Column(
            [
                ft.Container(height=88, bgcolor=SUPERFICIE_ELEVADA, border_radius=RAIO_CONTROLE),
                ft.Container(width=180, height=16, bgcolor=SUPERFICIE_ELEVADA, border_radius=RAIO_CONTROLE),
                ft.Container(width=220, height=12, bgcolor=SUPERFICIE_ELEVADA, border_radius=RAIO_CONTROLE),
                ft.Container(width=120, height=12, bgcolor=SUPERFICIE_ELEVADA, border_radius=RAIO_CONTROLE),
            ],
            spacing=ESPACAMENTO_2,
        ),
    )


def avatar(nome, foto_url="", tamanho=48):
    """Foto de perfil redonda; sem foto, mostra as iniciais do nome."""
    if foto_url:
        conteudo = ft.Image(
            src=foto_url, width=tamanho, height=tamanho, fit=ft.BoxFit.COVER,
            error_content=ft.Icon(ft.Icons.PERSON, color=TEXTO_SUAVE),
        )
    else:
        partes = (nome or "?").split()
        iniciais = "".join(parte[0] for parte in partes[:2]).upper() or "?"
        conteudo = ft.Text(iniciais, color=TEXTO_ESCURO, weight="bold", size=tamanho * 0.38)
    return ft.Container(
        conteudo,
        width=tamanho,
        height=tamanho,
        border_radius=tamanho / 2,
        bgcolor=LARANJA,
        alignment=ft.Alignment(0, 0),
        clip_behavior=ft.ClipBehavior.ANTI_ALIAS,
    )


ROTULOS_NOTA = {1: "Ruim", 2: "Regular", 3: "Boa", 4: "Muito boa", 5: "Excelente"}


def estrelas_fixas(nota, tamanho=16, cor=LARANJA):
    """Cinco estrelas só para leitura (cheias até a nota, o resto vazado)."""
    return ft.Row(
        [
            ft.Icon(
                ft.Icons.STAR if n <= nota else ft.Icons.STAR_BORDER,
                color=cor if n <= nota else TEXTO_SUAVE, size=tamanho,
            )
            for n in range(1, 6)
        ],
        spacing=0,
        tooltip=f"{nota} de 5 estrelas",
    )


def seletor_estrelas(nota=0, ao_mudar=None, tamanho=36, ativo=True):
    """Cinco estrelas tocáveis. Devolve (controle, estado); estado["nota"] guarda a escolha.

    Com ativo=False as estrelas ficam cinzas e não respondem (ex.: quem ainda não jogou).
    """
    estado = {"nota": nota}
    rotulo = ft.Text(size=TAMANHO_LEGENDA, color=TEXTO_SUAVE, text_align=ft.TextAlign.CENTER)
    botoes = []

    def pintar():
        for indice, botao in enumerate(botoes, start=1):
            cheia = ativo and indice <= estado["nota"]
            botao.icon = ft.Icons.STAR if cheia else ft.Icons.STAR_BORDER
            botao.icon_color = LARANJA if cheia else TEXTO_SUAVE
        rotulo.value = (
            f"{estado['nota']} de 5 · {ROTULOS_NOTA[estado['nota']]}" if ativo and estado["nota"]
            else ("Toque nas estrelas para dar sua nota" if ativo else "")
        )
        rotulo.visible = bool(rotulo.value)

    def escolher(valor):
        estado["nota"] = valor
        pintar()
        if ao_mudar:
            ao_mudar(valor)
        else:
            controle.update()

    botoes.extend(
        ft.IconButton(
            icon=ft.Icons.STAR_BORDER,
            icon_size=tamanho,
            tooltip=f"{n} estrela(s) · {ROTULOS_NOTA[n]}" if ativo else None,
            on_click=(lambda e, n=n: escolher(n)) if ativo else None,
            disabled=not ativo,
            width=max(AREA_TOQUE, tamanho + 12),
            height=max(AREA_TOQUE, tamanho + 12),
            style=ft.ButtonStyle(padding=0),
        )
        for n in range(1, 6)
    )
    pintar()
    controle = ft.Column(
        [ft.Row(botoes, alignment=ft.MainAxisAlignment.CENTER, spacing=0), rotulo],
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        spacing=2,
    )
    return controle, estado


def abas(itens):
    """Abas [(rótulo, ícone, conteúdo)] sem TabBarView, que exige altura fixa: a página inteira rola."""
    corpo = ft.Container(content=itens[0][2])

    def trocar_aba(e):
        corpo.content = itens[e.control.selected_index][2]
        corpo.update()

    return ft.Tabs(
        content=ft.Column(
            [
                ft.TabBar(
                    tabs=[ft.Tab(label=rotulo, icon=icone) for rotulo, icone, _ in itens],
                    indicator_color=LARANJA, label_color=LARANJA,
                    unselected_label_color=TEXTO_SUAVE, divider_color=BORDA,
                ),
                corpo,
            ],
            spacing=ESPACAMENTO_1,
        ),
        length=len(itens),
        selected_index=0,
        on_change=trocar_aba,
    )

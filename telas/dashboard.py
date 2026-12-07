"""Dashboard do gestor: horários mais usados, recebimentos e cupons para horários ociosos.

Os gráficos são feitos com Containers (sem biblioteca de gráficos): uma cor por papel,
dica (tooltip) em cada barra/célula e os números principais escritos ao lado.
"""

import asyncio

import flet as ft

from database import (
    PERCENTUAIS_CUPOM,
    LIMITE_OCIOSO,
    agora_local,
    criar_cupom,
    dashboard_gestor,
    encerrar_cupom,
    listar_cupons_gestor,
    listar_quadras_gestor,
)
from ui.componentes import (
    cartao,
    estado_vazio,
    exibir_data,
    formatar_preco,
    link_whatsapp,
    tratar_erro,
)
from ui.tema import (
    AMBAR,
    AREA_TOQUE,
    BORDA,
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
    TAMANHO_TITULO_CARTAO,
    TAMANHO_TITULO_TELA,
    TEXTO,
    TEXTO_ESCURO,
    TEXTO_SUAVE,
    VERDE,
    VERMELHO_SUAVE,
)

ALTURA_GRAFICO = 140


def _porcentagem(taxa):
    if 0 < taxa < 0.01:
        return "<1%"  # evita mostrar "0%" quando há reservas
    return f"{taxa * 100:.0f}%"


def _fim_exibicao(hora):
    return "24:00" if hora == "00:00" else hora


def _titulo(icone, texto, legenda=None):
    linhas = [ft.Row([ft.Icon(icone, color=LARANJA), ft.Text(texto, size=TAMANHO_TITULO_CARTAO,
                                                              weight="bold", color=TEXTO)],
                     spacing=ESPACAMENTO_1)]
    if legenda:
        linhas.append(ft.Text(legenda, color=TEXTO_SUAVE, size=TAMANHO_LEGENDA))
    return ft.Column(linhas, spacing=4)


def _indicador(icone, titulo, valor, legenda):
    # 2 por linha no celular, 3 no computador.
    return ft.Container(
        col={"xs": 6, "md": 4},
        content=cartao(
            ft.Column(
                [
                    ft.Row([ft.Icon(icone, color=LARANJA, size=18),
                            ft.Text(titulo, color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, expand=True)],
                           spacing=ESPACAMENTO_1),
                    ft.Text(valor, color=TEXTO, size=22, weight="bold"),
                    ft.Text(legenda, color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                ],
                spacing=4,
            ),
            padding=ESPACAMENTO_2,
        ),
    )


def _amostra(cor, texto, contorno=False):
    return ft.Row(
        [
            ft.Container(width=12, height=12, border_radius=3,
                         bgcolor=None if contorno else cor, border=ft.Border.all(2, cor)),
            ft.Text(texto, color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
        ],
        spacing=4,
    )


def _grafico_recebimentos(linha_tempo):
    """Barras por dia: recebido (verde, cheio) nos últimos dias e previsto (laranja, contorno)."""
    hoje = agora_local().date().isoformat()
    maior = max((max(d["recebido"], d["previsto"]) for d in linha_tempo), default=0) or 1
    barras = []
    for dia in linha_tempo:
        valor = dia["recebido"] or dia["previsto"]
        previsto = not dia["recebido"] and dia["previsto"] > 0
        altura = max(2, ALTURA_GRAFICO * valor / maior) if valor else 2
        cor = LARANJA if previsto else VERDE
        dica = (
            f"{exibir_data(dia['data'])}: "
            + (f"{formatar_preco(dia['recebido'])} recebido" if dia["recebido"] else "")
            + (" · " if dia["recebido"] and dia["previsto"] else "")
            + (f"{formatar_preco(dia['previsto'])} a receber" if dia["previsto"] else "")
            + ("nada" if not valor else "")
        )
        barras.append(
            ft.Container(
                expand=1,
                height=ALTURA_GRAFICO,
                tooltip=dica,
                alignment=ft.Alignment(0, 1),
                content=ft.Container(
                    height=altura,
                    bgcolor=(cor if not previsto else ft.Colors.with_opacity(0.25, cor)) if valor else BORDA,
                    border=ft.Border.all(2, cor) if previsto else None,
                    border_radius=ft.BorderRadius.only(top_left=4, top_right=4),
                ),
                border=ft.Border.only(left=ft.BorderSide(2, TEXTO_SUAVE)) if dia["data"] == hoje else None,
            )
        )
    primeiro, ultimo = linha_tempo[0]["data"], linha_tempo[-1]["data"]
    return ft.Column(
        [
            ft.Row([_amostra(VERDE, "Recebido"), _amostra(LARANJA, "A receber (reservas confirmadas)", True)],
                   wrap=True, spacing=ESPACAMENTO_2),
            ft.Row(barras, spacing=2, vertical_alignment=ft.CrossAxisAlignment.END),
            ft.Row(
                [
                    ft.Text(exibir_data(primeiro)[:5], color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                    ft.Text("| hoje", color=TEXTO, size=TAMANHO_LEGENDA, weight="bold"),
                    ft.Text(exibir_data(ultimo)[:5], color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
            ),
        ],
        spacing=ESPACAMENTO_1,
    )


def _mapa_calor(dados):
    """Dia da semana x horário: quanto mais escuro o laranja, mais reservas."""
    maior = dados["maior_uso"] or 1
    cabecalho = ft.Row(
        [ft.Container(width=44)]
        + [ft.Container(ft.Text(dia, size=TAMANHO_LEGENDA, color=TEXTO_SUAVE), expand=1,
                        alignment=ft.Alignment(0, 0)) for dia in dados["dias_semana"]],
        spacing=2,
    )
    linhas = [cabecalho]
    for hora in dados["horas"]:
        celulas = [ft.Container(ft.Text(hora, size=TAMANHO_LEGENDA, color=TEXTO_SUAVE), width=44)]
        for indice, dia in enumerate(dados["dias_semana"]):
            quantidade = dados["mapa_uso"].get((indice, hora), 0)
            celulas.append(
                ft.Container(
                    expand=1,
                    height=22,
                    border_radius=4,
                    bgcolor=ft.Colors.with_opacity(0.15 + 0.85 * quantidade / maior, LARANJA)
                    if quantidade else SUPERFICIE_ELEVADA,
                    tooltip=f"{dia} {hora}: {quantidade} reserva(s)",
                    alignment=ft.Alignment(0, 0),
                    content=ft.Text(str(quantidade), size=10, color=TEXTO_ESCURO if quantidade / maior > 0.5 else TEXTO)
                    if quantidade else None,
                )
            )
        linhas.append(ft.Row(celulas, spacing=2))
    escala = ft.Row(
        [ft.Text("menos", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA)]
        + [ft.Container(width=18, height=10, border_radius=3,
                        bgcolor=ft.Colors.with_opacity(0.15 + 0.85 * passo / 4, LARANJA)) for passo in range(5)]
        + [ft.Text("mais reservas", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA)],
        spacing=4,
    )
    return ft.Column([escala, *linhas], spacing=2)


def _barras_ocupacao(ocupacao_hora):
    """Uma linha por horário do dia, com a % escrita; ociosos recebem o rótulo "ocioso"."""
    linhas = []
    for item in ocupacao_hora:
        ocioso = item["taxa"] < LIMITE_OCIOSO
        partes = []
        cheio = round(item["taxa"] * 100)
        if cheio:
            partes.append(ft.Container(height=10, bgcolor=LARANJA, expand=cheio))
        if 100 - cheio:
            partes.append(ft.Container(height=10, expand=100 - cheio))
        linhas.append(
            ft.Row(
                [
                    ft.Text(item["hora"], color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, width=44),
                    ft.Container(ft.Row(partes, spacing=0), bgcolor=SUPERFICIE_ELEVADA, border_radius=4,
                                 clip_behavior=ft.ClipBehavior.ANTI_ALIAS, expand=True),
                    ft.Text(
                        _porcentagem(item["taxa"]) + (" · ocioso" if ocioso else ""),
                        color=AMBAR if ocioso else TEXTO, size=TAMANHO_LEGENDA, width=92,
                    ),
                ],
                spacing=ESPACAMENTO_1,
                tooltip=f"{item['hora']}: {item['reservas']} de {item['oferecidos']} horários reservados",
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            )
        )
    return ft.Column(linhas, spacing=4)


def construir_tela_dashboard(ctx):
    page = ctx.page
    owner_id = ctx.sessao_usuario["id"]
    quadras = listar_quadras_gestor(owner_id)
    ids = {quadra["id"] for quadra in quadras}
    if ctx.quadra_dashboard not in ids:
        ctx.quadra_dashboard = None
    dados = dashboard_gestor(owner_id, ctx.quadra_dashboard, ctx.periodo_dashboard)
    cupons = listar_cupons_gestor(owner_id)
    if ctx.quadra_dashboard is not None:
        cupons = [c for c in cupons if c["quadra_id"] == ctx.quadra_dashboard]

    def trocar_quadra(e):
        ctx.quadra_dashboard = int(e.control.value) if e.control.value != "todas" else None
        ctx.reconstruir_rota()

    def trocar_periodo(e):
        ctx.periodo_dashboard = int(next(iter(e.control.selected)))
        ctx.reconstruir_rota()

    filtros = ft.Row(
        [
            ft.Dropdown(
                label="Quadra",
                value=str(ctx.quadra_dashboard) if ctx.quadra_dashboard else "todas",
                options=[ft.DropdownOption(key="todas", text="Todas as quadras")]
                + [ft.DropdownOption(key=str(q["id"]), text=q["nome"]) for q in quadras],
                width=260,
                bgcolor=SUPERFICIE,
                on_select=trocar_quadra,
            ),
            ft.SegmentedButton(
                selected=[str(ctx.periodo_dashboard)],
                segments=[ft.Segment(value=str(d), label=ft.Text(f"{d} dias")) for d in (7, 15, 30)],
                on_change=trocar_periodo,
            ),
        ],
        wrap=True,
        spacing=ESPACAMENTO_2,
        run_spacing=ESPACAMENTO_1,
        vertical_alignment=ft.CrossAxisAlignment.CENTER,
    )

    indicadores = ft.ResponsiveRow(
        [
            _indicador(ft.Icons.PAID, "Recebido", formatar_preco(dados["recebido_14_dias"]), "últimos 14 dias"),
            _indicador(ft.Icons.ACCOUNT_BALANCE_WALLET, "A receber", formatar_preco(dados["a_receber"]),
                       "reservas confirmadas ainda não pagas"),
            _indicador(ft.Icons.PAYMENTS, "Faturamento", formatar_preco(dados["faturamento_periodo"]),
                       f"{dados['reservas_periodo']} jogos nos últimos {dados['dias']} dias"),
            _indicador(ft.Icons.CALENDAR_MONTH, "Ocupação", _porcentagem(dados["taxa_ocupacao"]),
                       "horários reservados / oferecidos"),
            _indicador(ft.Icons.RECEIPT_LONG, "Ticket médio", formatar_preco(dados["ticket_medio"]), "por reserva"),
            _indicador(ft.Icons.LOCAL_OFFER, "Descontos de cupom", formatar_preco(dados["desconto_cupons"]),
                       f"{dados['reservas_com_cupom']} reserva(s) com cupom"),
        ],
        spacing=ESPACAMENTO_2,
        run_spacing=ESPACAMENTO_2,
    )

    tem_dinheiro = any(d["recebido"] or d["previsto"] for d in dados["linha_tempo"])
    cartao_recebimentos = cartao(
        ft.Column(
            [
                _titulo(ft.Icons.INSIGHTS, "Quando você recebe",
                        "Pagamentos dos rachas por dia e o que as reservas confirmadas ainda vão render. "
                        "Toque numa barra para ver o valor."),
                _grafico_recebimentos(dados["linha_tempo"]) if tem_dinheiro else estado_vazio(
                    ft.Icons.PAID, "Nenhum pagamento ainda",
                    "Quando jogadores pagarem o racha ou confirmarem reservas, os valores aparecem aqui.",
                ),
            ],
            spacing=ESPACAMENTO_2,
        ),
        padding=ESPACAMENTO_2,
    )

    mais_usados = sorted(dados["mapa_uso"].items(), key=lambda item: -item[1])[:3]
    cartao_uso = cartao(
        ft.Column(
            [
                _titulo(ft.Icons.LOCAL_FIRE_DEPARTMENT, "Horários mais usados",
                        f"Reservas por dia da semana e horário (últimos {dados['dias']} dias e próximos 14)."),
                ft.Row(
                    [
                        ft.Container(
                            ft.Text(f"{dados['dias_semana'][dia]} {hora} · {qtd}x", color=TEXTO_ESCURO,
                                    size=TAMANHO_LEGENDA, weight="bold"),
                            bgcolor=LARANJA, border_radius=RAIO_CHIP,
                            padding=ft.Padding.symmetric(horizontal=10, vertical=4),
                        )
                        for (dia, hora), qtd in mais_usados
                    ],
                    wrap=True, spacing=ESPACAMENTO_1,
                ) if mais_usados else ft.Text("Ainda não há reservas no período.", color=TEXTO_SUAVE),
                _mapa_calor(dados) if dados["horas"] else ft.Container(),
            ],
            spacing=ESPACAMENTO_2,
        ),
        padding=ESPACAMENTO_2,
    )

    # --- Cupom para horários ociosos -------------------------------------------------
    def abrir_cupom(faixa=None):
        if not quadras:
            ctx.avisar("Cadastre uma quadra antes de criar cupons.")
            return
        horas = sorted({item["hora"] for item in dados["ocupacao_hora"]}) or [f"{h:02d}:00" for h in range(24)]
        fins = sorted({_somar(hora, dados) for hora in horas}, key=lambda h: (h == "00:00", h))
        quadra = ft.Dropdown(
            label="Quadra", width=280, bgcolor=SUPERFICIE,
            value=str(ctx.quadra_dashboard or quadras[0]["id"]),
            options=[ft.DropdownOption(key=str(q["id"]), text=q["nome"]) for q in quadras],
        )
        inicio = ft.Dropdown(label="Das", width=130, bgcolor=SUPERFICIE,
                             value=(faixa or {}).get("hora_inicio", horas[0]),
                             options=[ft.DropdownOption(key=h, text=h) for h in horas])
        fim = ft.Dropdown(label="Até", width=130, bgcolor=SUPERFICIE,
                          value=(faixa or {}).get("hora_fim", fins[-1]),
                          options=[ft.DropdownOption(key=h, text=_fim_exibicao(h)) for h in fins])
        percentual = ft.Dropdown(label="Desconto", width=130, bgcolor=SUPERFICIE, value="20",
                                 options=[ft.DropdownOption(key=str(p), text=f"{p}%") for p in PERCENTUAIS_CUPOM])
        validade = ft.Dropdown(label="Vale por", width=150, bgcolor=SUPERFICIE, value="7",
                               options=[ft.DropdownOption(key=str(d), text=f"{d} dias") for d in (3, 7, 14)])
        limite = ft.Dropdown(label="Limite de usos", width=170, bgcolor=SUPERFICIE, value="0",
                             options=[ft.DropdownOption(key="0", text="Sem limite")]
                             + [ft.DropdownOption(key=str(n), text=f"{n} reservas") for n in (5, 10, 20)])
        erro = ft.Text(color=VERMELHO_SUAVE, size=TAMANHO_LEGENDA)

        async def criar(e):
            try:
                cupom = await asyncio.to_thread(
                    criar_cupom, owner_id, int(quadra.value), int(percentual.value), inicio.value, fim.value,
                    int(validade.value), int(limite.value),
                )
            except Exception as falha:
                tratar_erro(ctx, falha, "Não foi possível criar o cupom.", erro)
                return
            nome = next(q["nome"] for q in quadras if q["id"] == int(quadra.value))
            mensagem = (
                f"{cupom['percentual']}% de desconto na {nome}! Use o cupom {cupom['codigo']} para reservar "
                f"horários das {inicio.value} às {_fim_exibicao(fim.value)} até {exibir_data(cupom['valido_ate'])}."
            )

            async def copiar(ev):
                await ft.Clipboard().set(cupom["codigo"])
                ctx.avisar("Código copiado.")

            dialogo.title = ft.Text("Cupom liberado!")
            dialogo.content = ft.Column(
                [
                    ft.Container(
                        ft.Text(cupom["codigo"], size=24, weight="bold", color=TEXTO_ESCURO, selectable=True),
                        bgcolor=LARANJA, border_radius=RAIO_CONTROLE, padding=ESPACAMENTO_2,
                        alignment=ft.Alignment(0, 0),
                    ),
                    ft.Text(mensagem, color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                    ft.Text(
                        f"{cupom['avisados']} jogador(es) que favoritaram ou já reservaram a quadra "
                        "receberam uma notificação.",
                        color=VERDE, size=TAMANHO_LEGENDA,
                    ),
                ],
                tight=True, spacing=ESPACAMENTO_2,
                width=min(380, max(260, (page.width or 412) - 48)),
            )
            dialogo.actions = [
                ft.OutlinedButton("Copiar código", icon=ft.Icons.COPY, height=AREA_TOQUE, on_click=copiar),
                ft.FilledButton("Divulgar no WhatsApp", icon=ft.Icons.SHARE, height=AREA_TOQUE, bgcolor=VERDE,
                                color=TEXTO, url=link_whatsapp(mensagem)),
                ft.TextButton("Fechar", height=AREA_TOQUE, on_click=lambda ev: (ctx.fechar_dialogo(),
                                                                                  ctx.reconstruir_rota())),
            ]
            page.update()

        dialogo = ft.AlertDialog(
            modal=True,
            title=ft.Text("Liberar cupom de desconto"),
            content=ft.Column(
                [
                    ft.Text(
                        "O desconto vale só para reservas na faixa de horário escolhida. "
                        "Jogadores que já conhecem a quadra são avisados.",
                        color=TEXTO_SUAVE, size=TAMANHO_LEGENDA,
                    ),
                    quadra,
                    ft.Row([inicio, fim], wrap=True, spacing=ESPACAMENTO_1),
                    ft.Row([percentual, validade], wrap=True, spacing=ESPACAMENTO_1),
                    limite,
                    erro,
                ],
                tight=True, spacing=ESPACAMENTO_2, scroll=ft.ScrollMode.AUTO,
                width=min(380, max(260, (page.width or 412) - 48)),
            ),
            actions=[
                ft.OutlinedButton("Cancelar", height=AREA_TOQUE, on_click=lambda e: ctx.fechar_dialogo()),
                ft.FilledButton("Liberar cupom", icon=ft.Icons.LOCAL_OFFER, height=AREA_TOQUE,
                                bgcolor=LARANJA, color=TEXTO_ESCURO, on_click=criar),
            ],
        )
        ctx.abrir_dialogo(dialogo)

    linhas_ociosas = [
        ft.Container(
            content=ft.Row(
                [
                    ft.Icon(ft.Icons.HOURGLASS_EMPTY, color=AMBAR),
                    ft.Column(
                        [
                            ft.Text(f"{faixa['hora_inicio']}–{_fim_exibicao(faixa['hora_fim'])}",
                                    color=TEXTO, weight="bold"),
                            ft.Text(f"só {_porcentagem(faixa['taxa'])} ocupado · {faixa['horarios']} horário(s)",
                                    color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                        ],
                        spacing=0,
                        expand=True,
                    ),
                    ft.FilledButton(
                        "Liberar cupom", icon=ft.Icons.LOCAL_OFFER, height=AREA_TOQUE,
                        bgcolor=LARANJA, color=TEXTO_ESCURO,
                        on_click=lambda e, f=faixa: abrir_cupom(f),
                    ),
                ],
                # Sem wrap: num Row com wrap, um filho com expand quebra o layout (caixa cinza).
                spacing=ESPACAMENTO_2,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            bgcolor=SUPERFICIE_ELEVADA,
            border_radius=RAIO_CONTROLE,
            padding=ESPACAMENTO_2,
        )
        for faixa in dados["faixas_ociosas"]
    ]
    cartao_ociosos = cartao(
        ft.Column(
            [
                _titulo(ft.Icons.HOURGLASS_EMPTY, "Horários ociosos",
                        f"Faixas com menos de {_porcentagem(LIMITE_OCIOSO)} de ocupação. Um cupom de desconto "
                        "ajuda a encher esses horários."),
                *(linhas_ociosas or [ft.Text("Nenhum horário ocioso: sua agenda está bem ocupada!", color=VERDE)]),
                ft.OutlinedButton("Criar cupom para outra faixa", icon=ft.Icons.ADD, height=AREA_TOQUE,
                                  on_click=lambda e: abrir_cupom()),
                ft.Divider(color=BORDA),
                ft.Text("Ocupação por horário", color=TEXTO, weight="bold"),
                _barras_ocupacao(dados["ocupacao_hora"]) if dados["ocupacao_hora"] else ft.Text(
                    "Sem horários no período.", color=TEXTO_SUAVE),
            ],
            spacing=ESPACAMENTO_2,
        ),
        padding=ESPACAMENTO_2,
    )

    def encerrar(cupom):
        if encerrar_cupom(cupom["id"], owner_id):
            ctx.avisar(f"Cupom {cupom['codigo']} encerrado.")
        ctx.reconstruir_rota()

    hoje = agora_local().date().isoformat()
    linhas_cupons = []
    for cupom in cupons:
        if cupom["vigente"]:
            situacao, cor = "Ativo", VERDE
        elif not cupom["ativo"]:
            situacao, cor = "Encerrado", TEXTO_SUAVE
        elif cupom["valido_ate"] < hoje:
            situacao, cor = "Vencido", TEXTO_SUAVE
        else:
            situacao, cor = "Esgotado", AMBAR
        usos = f"{cupom['usos']}/{cupom['limite_usos']}" if cupom["limite_usos"] else f"{cupom['usos']}"
        linhas_cupons.append(
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Row([
                                ft.Text(cupom["codigo"], color=TEXTO, weight="bold", selectable=True),
                                ft.Container(ft.Text(situacao, size=TAMANHO_LEGENDA, color=TEXTO_ESCURO, weight="bold"),
                                             bgcolor=cor, border_radius=RAIO_CHIP,
                                             padding=ft.Padding.symmetric(horizontal=8, vertical=2)),
                            ], spacing=ESPACAMENTO_1, wrap=True),
                            ft.Text(
                                f"{cupom['percentual']}% · {cupom['quadra']} · {cupom['hora_inicio']}–"
                                f"{_fim_exibicao(cupom['hora_fim'])} · até {exibir_data(cupom['valido_ate'])}",
                                color=TEXTO_SUAVE, size=TAMANHO_LEGENDA,
                            ),
                            ft.Text(
                                f"{usos} uso(s) · {formatar_preco(cupom['desconto_total'])} em descontos",
                                color=TEXTO_SUAVE, size=TAMANHO_LEGENDA,
                            ),
                        ],
                        spacing=2,
                        expand=True,
                    ),
                    ft.TextButton("Encerrar", icon=ft.Icons.CLOSE, on_click=lambda e, c=cupom: encerrar(c),
                                  visible=cupom["vigente"]),
                ],
            )
        )
    cartao_cupons = cartao(
        ft.Column(
            [
                _titulo(ft.Icons.LOCAL_OFFER, "Seus cupons"),
                *(linhas_cupons or [ft.Text("Nenhum cupom criado ainda.", color=TEXTO_SUAVE)]),
            ],
            spacing=ESPACAMENTO_2,
        ),
        padding=ESPACAMENTO_2,
    )

    conteudo = [
        ft.Text("Dashboard", size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
        filtros,
        indicadores,
        cartao_recebimentos,
        cartao_uso,
        cartao_ociosos,
        cartao_cupons,
    ]
    if not quadras:
        conteudo = [estado_vazio(ft.Icons.STADIUM, "Você ainda não tem quadras",
                                 "Cadastre uma quadra para ver o dashboard.", "Cadastrar quadra",
                                 lambda e: ctx.navegar("/cadastrar"))]
    return ft.View(
        [
            ft.AppBar(title=ft.Text("Dashboard"), bgcolor=ft.Colors.TRANSPARENT, actions=ctx.acoes_appbar()),
            ft.Container(
                max_width=960,
                content=ft.Column(conteudo, spacing=ESPACAMENTO_2,
                                  horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
            ),
            ft.Container(height=ESPACAMENTO_3),
        ],
        route="/dashboard",
        scroll=ft.ScrollMode.AUTO,
        padding=ESPACAMENTO_2,
        bgcolor=FUNDO,
        horizontal_alignment=ft.CrossAxisAlignment.CENTER,
    )


def _somar(hora, dados):
    """Fim do horário que começa em `hora` (usa a duração da grade do período)."""
    horas = [item["hora"] for item in dados["ocupacao_hora"]]
    duracao = 60
    if len(horas) > 1:
        duracao = (int(horas[1][:2]) * 60 + int(horas[1][3:])) - (int(horas[0][:2]) * 60 + int(horas[0][3:]))
    total = int(hora[:2]) * 60 + int(hora[3:]) + duracao
    return f"{(total // 60) % 24:02d}:{total % 60:02d}"

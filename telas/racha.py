"""Racha: dividir o valor de uma reserva com outros jogadores.

O responsável pela reserva chama amigos pelo usuário (notificação no app) ou manda
o link /racha/<codigo> no WhatsApp. Quem abre o link cai nesta tela (fazendo login
antes, se precisar) e entra no racha com um toque.
"""

import asyncio

import flet as ft

from database import (
    METODOS_PAGAMENTO,
    convidar_para_racha,
    entrar_no_racha,
    obter_racha,
    pagar_parte_racha,
    sair_do_racha,
)
from ui.componentes import (
    avatar,
    botao_principal,
    campo_formulario,
    cartao,
    estado_vazio,
    exibir_data,
    formatar_preco,
    link_whatsapp,
    rotulo_dia,
    tratar_erro,
)
from ui.tema import (
    AMBAR,
    AREA_TOQUE,
    ESPACAMENTO_1,
    ESPACAMENTO_2,
    ESPACAMENTO_3,
    FUNDO,
    LARANJA,
    RAIO_CHIP,
    RAIO_CONTROLE,
    SUPERFICIE_ELEVADA,
    TAMANHO_LEGENDA,
    TAMANHO_TEXTO,
    TAMANHO_TITULO_CARTAO,
    TAMANHO_TITULO_TELA,
    TEXTO,
    TEXTO_ESCURO,
    TEXTO_SUAVE,
    VERDE,
    VERMELHO_SUAVE,
)

ROTULOS_PAPEL = {"dono": ("Responsável", LARANJA), "confirmado": ("Confirmado", VERDE), "convidado": ("Convidado", AMBAR)}


def mensagem_convite(racha, link):
    return (
        f"Bora rachar a quadra? ⚽ {racha['quadra']}, {rotulo_dia(racha['data']).split()[0]} "
        f"{exibir_data(racha['data'])} às {racha['hora']}. Dividindo, fica "
        f"{formatar_preco(racha['valor_total'] / (racha['pessoas'] + 1))} por pessoa. "
        f"Entra no racha pelo app: {link}"
    )


def _selo(texto, cor):
    return ft.Container(
        ft.Text(texto, size=TAMANHO_LEGENDA, color=TEXTO_ESCURO, weight="bold"),
        bgcolor=cor,
        border_radius=RAIO_CHIP,
        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
    )


def construir_tela_racha(ctx, codigo):
    page = ctx.page
    usuario_id = ctx.sessao_usuario["id"]
    rota = f"/racha/{codigo}"
    racha = obter_racha(codigo, usuario_id)

    def view(controles):
        return ft.View(
            [
                ft.AppBar(title=ft.Text("Racha"), bgcolor=ft.Colors.TRANSPARENT, actions=ctx.acoes_appbar()),
                ft.Container(max_width=720, content=ft.Column(
                    controles, spacing=ESPACAMENTO_2, horizontal_alignment=ft.CrossAxisAlignment.STRETCH
                )),
            ],
            route=rota,
            scroll=ft.ScrollMode.AUTO,
            padding=ESPACAMENTO_2,
            bgcolor=FUNDO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )

    if racha is None:
        return view([
            estado_vazio(
                ft.Icons.LINK_OFF, "Convite não encontrado",
                "O link pode estar incompleto ou a reserva foi removida.",
                "Ir para o início", lambda e: ctx.navegar(ctx.rota_inicial()),
            )
        ])

    link = ctx.link_publico(rota)

    async def executar(funcao, *argumentos, sucesso, generica):
        try:
            resultado = await asyncio.to_thread(funcao, *argumentos)
        except Exception as erro:
            tratar_erro(ctx, erro, generica)
            return None
        ctx.avisar(sucesso if not callable(sucesso) else sucesso(resultado))
        ctx.reconstruir_rota()
        return resultado

    async def entrar(e):
        await executar(
            entrar_no_racha, codigo, usuario_id,
            sucesso=lambda novo: "Você entrou no racha!" if novo else "Você já estava neste racha.",
            generica="Não foi possível entrar no racha.",
        )

    def confirmar_saida(e):
        async def sair(evento):
            ctx.fechar_dialogo()
            await executar(sair_do_racha, codigo, usuario_id, sucesso="Você saiu do racha.",
                           generica="Não foi possível sair do racha.")

        ctx.abrir_dialogo(ft.AlertDialog(
            modal=True,
            title=ft.Text("Sair do racha?"),
            content=ft.Text("O valor volta a ser dividido entre quem continuar."),
            actions=[
                ft.OutlinedButton("Voltar", height=AREA_TOQUE, on_click=lambda ev: ctx.fechar_dialogo()),
                ft.FilledButton("Sair", height=AREA_TOQUE, bgcolor=VERMELHO_SUAVE, color=TEXTO_ESCURO, on_click=sair),
            ],
        ))

    def chamar_pelo_app(e):
        campo = campo_formulario("Usuário do jogador", prefix_icon=ft.Icons.ALTERNATE_EMAIL, autofocus=True)
        erro = ft.Text(color=VERMELHO_SUAVE, size=TAMANHO_LEGENDA)

        async def enviar(evento):
            try:
                nome = await asyncio.to_thread(convidar_para_racha, racha["id"], usuario_id, campo.value)
            except Exception as falha:
                tratar_erro(ctx, falha, "Não foi possível enviar o convite.", erro)
                return
            ctx.fechar_dialogo()
            ctx.avisar(f"Convite enviado para {nome}. Ele recebe uma notificação no app.")
            ctx.reconstruir_rota()

        campo.on_submit = enviar
        ctx.abrir_dialogo(ft.AlertDialog(
            modal=True,
            title=ft.Text("Chamar jogador pelo app"),
            content=ft.Column(
                [ft.Text("Digite o nome de usuário de quem você quer chamar.", color=TEXTO_SUAVE), campo, erro],
                tight=True, width=min(380, max(240, (page.width or 412) - 48)),
            ),
            actions=[
                ft.OutlinedButton("Cancelar", height=AREA_TOQUE, on_click=lambda ev: ctx.fechar_dialogo()),
                ft.FilledButton("Convidar", height=AREA_TOQUE, on_click=enviar),
            ],
        ))

    async def copiar_link(e):
        await ft.Clipboard().set(link)
        ctx.avisar("Link copiado.")

    def pagar(e):
        """Pagamento simulado: escolhe Pix ou cartão, "processa" e mostra o comprovante."""
        estado = {"metodo": "pix"}
        chave_pix = f"00020126QUADRASEARCH{codigo}5204000053039865802BR6304SIMU"
        detalhe = ft.Column(spacing=ESPACAMENTO_1, horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        erro = ft.Text(color=VERMELHO_SUAVE, size=TAMANHO_LEGENDA)
        processando = ft.Row(
            [ft.ProgressRing(width=18, height=18, stroke_width=2, color=LARANJA),
             ft.Text("Processando pagamento…", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA)],
            visible=False, spacing=ESPACAMENTO_1,
        )
        botao_pagar = ft.FilledButton(
            f"Pagar {formatar_preco(racha['sua_parte'])}", icon=ft.Icons.LOCK, height=AREA_TOQUE,
            bgcolor=VERDE, color=TEXTO,
        )
        botao_voltar = ft.OutlinedButton("Voltar", height=AREA_TOQUE, on_click=lambda ev: ctx.fechar_dialogo())

        async def copiar_pix(ev):
            await ft.Clipboard().set(chave_pix)
            ctx.avisar("Código Pix copiado (é só um exemplo).")

        def desenhar_detalhe():
            if estado["metodo"] == "pix":
                detalhe.controls = [
                    ft.Container(
                        ft.Icon(ft.Icons.QR_CODE_2, size=120, color=TEXTO_ESCURO),
                        bgcolor=TEXTO, border_radius=RAIO_CONTROLE, padding=ESPACAMENTO_1,
                    ),
                    ft.Text("Pix copia e cola", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                    ft.Text(chave_pix, size=TAMANHO_LEGENDA, color=TEXTO, selectable=True, max_lines=2,
                            text_align=ft.TextAlign.CENTER),
                    ft.TextButton("Copiar código", icon=ft.Icons.COPY, on_click=copiar_pix),
                ]
            else:
                detalhe.controls = [
                    ft.Container(
                        ft.Column(
                            [
                                ft.Icon(ft.Icons.CREDIT_CARD, color=TEXTO),
                                ft.Text("•••• •••• •••• 4242", color=TEXTO, weight="bold"),
                                ft.Text("Cartão de teste do app", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                            ],
                            spacing=ESPACAMENTO_1,
                        ),
                        bgcolor=SUPERFICIE_ELEVADA, border_radius=RAIO_CONTROLE, padding=ESPACAMENTO_2,
                        width=260,
                    ),
                ]

        def trocar_metodo(ev):
            estado["metodo"] = next(iter(ev.control.selected))
            desenhar_detalhe()
            page.update()

        async def confirmar(ev):
            botao_pagar.disabled = botao_voltar.disabled = True
            processando.visible = True
            erro.value = ""
            page.update()
            await asyncio.sleep(1.2)  # simula a confirmação do banco
            try:
                resultado = await asyncio.to_thread(pagar_parte_racha, codigo, usuario_id, estado["metodo"])
            except Exception as falha:
                botao_pagar.disabled = botao_voltar.disabled = False
                processando.visible = False
                tratar_erro(ctx, falha, "Não foi possível concluir o pagamento.", erro)
                return
            conteudo.controls = [
                ft.Icon(ft.Icons.CHECK_CIRCLE, color=VERDE, size=56),
                ft.Text("Pagamento aprovado", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO),
                ft.Text(
                    f"{formatar_preco(resultado['valor'])} via {METODOS_PAGAMENTO[estado['metodo']]}",
                    color=TEXTO,
                ),
                ft.Text(f"Transação {resultado['transacao']}", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                ft.Text(
                    "Todo mundo pagou: o racha está quitado!" if resultado["quitado"]
                    else "Assim que todos pagarem, o racha fica quitado.",
                    color=VERDE if resultado["quitado"] else TEXTO_SUAVE, size=TAMANHO_LEGENDA,
                ),
            ]
            conteudo.scroll = None  # sem rolagem o comprovante fica do tamanho do conteúdo
            dialogo.title = None
            dialogo.actions = [ft.FilledButton("Concluir", height=AREA_TOQUE, on_click=concluir)]
            page.update()

        def concluir(ev):
            ctx.fechar_dialogo()
            ctx.reconstruir_rota()

        botao_pagar.on_click = confirmar
        desenhar_detalhe()
        conteudo = ft.Column(
            [
                ft.Text(f"Sua parte: {formatar_preco(racha['sua_parte'])}", size=TAMANHO_TITULO_CARTAO,
                        weight="bold", color=TEXTO),
                ft.SegmentedButton(
                    selected=["pix"],
                    segments=[
                        ft.Segment(value="pix", label=ft.Text("Pix"), icon=ft.Icon(ft.Icons.PIX)),
                        ft.Segment(value="cartao", label=ft.Text("Cartão"), icon=ft.Icon(ft.Icons.CREDIT_CARD)),
                    ],
                    on_change=trocar_metodo,
                ),
                detalhe,
                ft.Text(
                    "Pagamento simulado para testar o app: nenhuma cobrança de verdade é feita.",
                    color=AMBAR, size=TAMANHO_LEGENDA, italic=True,
                ),
                processando,
                erro,
            ],
            tight=True, spacing=ESPACAMENTO_2, scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            width=min(380, max(260, (page.width or 412) - 48)),
        )
        dialogo = ft.AlertDialog(
            modal=True, title=ft.Text("Pagar minha parte"), content=conteudo,
            actions=[botao_voltar, botao_pagar],
        )
        ctx.abrir_dialogo(dialogo)

    # --- Cabeçalho ---------------------------------------------------------------------
    if not racha["aberto"]:
        situacao = _selo("Encerrado", TEXTO_SUAVE)
    elif racha["status"] == "aceita":
        situacao = _selo("Reserva confirmada", VERDE)
    else:
        situacao = _selo("Aguardando o gestor", AMBAR)
    cabecalho = cartao(
        ft.Column(
            [
                ft.Row([ft.Icon(ft.Icons.GROUPS, color=LARANJA), ft.Text("Racha da quadra", color=TEXTO_SUAVE)]),
                ft.Text(racha["quadra"], size=TAMANHO_TITULO_TELA, weight="bold", color=TEXTO),
                ft.Text(
                    f"{rotulo_dia(racha['data']).split()[0]}, {exibir_data(racha['data'])} às {racha['hora']} "
                    f"· {racha['duracao_minutos']} min",
                    color=TEXTO, size=TAMANHO_TEXTO,
                ),
                ft.Text(racha["endereco"], color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                ft.Text(f"Organizado por {racha['dono_nome']}", color=TEXTO_SUAVE, size=TAMANHO_LEGENDA),
                situacao,
            ],
            spacing=ESPACAMENTO_1,
        ),
        padding=ESPACAMENTO_3,
    )

    valores = cartao(
        ft.Column(
            [
                ft.Text("Fica por pessoa", color=TEXTO_SUAVE),
                ft.Text(formatar_preco(racha["valor_por_pessoa"]), size=36, weight="bold", color=LARANJA),
                ft.Text(
                    f"Total {formatar_preco(racha['valor_total'])} dividido entre {racha['pessoas']} "
                    f"{'pessoa' if racha['pessoas'] == 1 else 'pessoas'}"
                    + (f" · {racha['vagas']} vaga(s)" if racha["aberto"] else ""),
                    color=TEXTO_SUAVE, size=TAMANHO_LEGENDA,
                ),
                ft.ProgressBar(
                    value=min(1.0, racha["total_pago"] / racha["valor_total"]) if racha["valor_total"] else 0,
                    color=VERDE, bgcolor=SUPERFICIE_ELEVADA, bar_height=8, border_radius=4,
                ),
                ft.Text(
                    "Tudo pago! O racha está quitado." if racha["quitado"]
                    else f"Pago {formatar_preco(racha['total_pago'])} · falta {formatar_preco(racha['falta'])}",
                    color=VERDE if racha["quitado"] else TEXTO, size=TAMANHO_LEGENDA, weight="bold",
                ),
                ft.Text(
                    "Pagamento simulado: serve para testar o fluxo, nenhuma cobrança real é feita.",
                    color=TEXTO_SUAVE, size=TAMANHO_LEGENDA, italic=True,
                ),
            ],
            spacing=ESPACAMENTO_1,
        ),
        padding=ESPACAMENTO_3,
    )

    # --- Participantes -----------------------------------------------------------------
    pessoas = [{
        "nome": racha["dono_nome"], "foto_url": racha["dono_foto"], "status": "dono",
        "usuario_id": racha["jogador_id"], "pago": racha["dono_pago"],
    }]
    pessoas += racha["participantes"]
    linhas = []
    for pessoa in pessoas:
        rotulo, cor = ROTULOS_PAPEL[pessoa["status"]]
        voce = " (você)" if pessoa["usuario_id"] == usuario_id else ""
        linhas.append(
            ft.Row(
                [
                    avatar(pessoa["nome"], pessoa.get("foto_url"), 40),
                    ft.Text(pessoa["nome"] + voce, color=TEXTO, expand=True),
                    ft.Icon(ft.Icons.PAID, color=VERDE, size=20, tooltip="Já pagou")
                    if pessoa.get("pago") else ft.Container(),
                    _selo(rotulo, cor),
                ],
                spacing=ESPACAMENTO_2,
            )
        )
    lista = cartao(
        ft.Column(
            [ft.Text("Quem está no racha", size=TAMANHO_TITULO_CARTAO, weight="bold", color=TEXTO), *linhas],
            spacing=ESPACAMENTO_2,
        ),
        padding=ESPACAMENTO_3,
    )

    # --- Ações conforme quem está vendo --------------------------------------------------
    acoes = []
    papel = racha["papel"]
    participa = papel in ("dono", "confirmado")
    if not racha["aberto"]:
        acoes.append(ft.Text("Este racha foi encerrado: a reserva já começou ou foi cancelada.", color=TEXTO_SUAVE))
    else:
        if participa and racha["meu_pagamento"]:
            pagamento = racha["meu_pagamento"]
            acoes.append(_selo(
                f"Você pagou {formatar_preco(pagamento['valor'])} via {METODOS_PAGAMENTO[pagamento['metodo']]}",
                VERDE,
            ))
        elif participa and not racha["quitado"]:
            acoes.append(botao_principal(
                f"Pagar minha parte · {formatar_preco(racha['sua_parte'])}", pagar, ft.Icons.PAYMENTS,
                largura=290, cor=VERDE,
            ))

        if papel == "dono":
            acoes += [
                ft.FilledButton(
                    "Chamar no WhatsApp", icon=ft.Icons.SHARE, height=48, bgcolor=VERDE, color=TEXTO,
                    url=link_whatsapp(mensagem_convite(racha, link)),
                ),
                ft.OutlinedButton("Chamar pelo app", icon=ft.Icons.PERSON_ADD_ALT, height=48, on_click=chamar_pelo_app),
                ft.OutlinedButton("Copiar link", icon=ft.Icons.LINK, height=48, on_click=copiar_link),
            ]
        elif papel == "confirmado":
            if not racha["meu_pagamento"]:
                acoes.append(
                    ft.OutlinedButton("Sair do racha", icon=ft.Icons.LOGOUT, height=48, on_click=confirmar_saida)
                )
        elif racha["quitado"]:
            acoes.append(ft.Text("Este racha já foi pago por completo.", color=TEXTO_SUAVE))
        elif racha["vagas"] <= 0:
            acoes.append(ft.Text("O racha já está completo.", color=TEXTO_SUAVE))
        else:
            acoes.append(botao_principal("Entrar no racha", entrar, ft.Icons.GROUP_ADD, largura=240))
    acoes.append(
        ft.TextButton("Ver quadra", icon=ft.Icons.STADIUM, on_click=lambda e: ctx.navegar(f"/quadra/{racha['quadra_id']}"))
    )

    return view([
        cabecalho,
        valores,
        ft.Row(acoes, wrap=True, spacing=ESPACAMENTO_2, run_spacing=ESPACAMENTO_1),
        lista,
    ])

"""Testes do pagamento simulado do racha, avaliações, bloqueios, cupons e dashboard."""

from datetime import timedelta

import pytest

import database


@pytest.fixture
def racha(banco):
    reserva_id = banco["solicitar"]("18:00", jogadores_previstos=4)[0]
    assert database.responder_reserva(reserva_id, banco["gestor_id"], True)
    amigo = database.criar_usuario("amigo", "senha-do-amigo", "jogador", "Amigo")["id"]
    outro = database.criar_usuario("outro", "senha-do-outro", "jogador", "Outro")["id"]
    codigo = database.codigo_do_racha(reserva_id, banco["jogador_id"])
    database.entrar_no_racha(codigo, amigo)
    return {**banco, "reserva_id": reserva_id, "codigo": codigo, "amigo": amigo, "outro": outro}


# --- Pagamento do racha ----------------------------------------------------------------------

def test_pagamento_simulado_divide_o_que_falta_e_quita(racha):
    dono, amigo, codigo = racha["jogador_id"], racha["amigo"], racha["codigo"]
    assert database.obter_racha(codigo, amigo)["sua_parte"] == 50.0

    pago = database.pagar_parte_racha(codigo, amigo, "pix")
    assert pago["valor"] == 50.0 and not pago["quitado"] and pago["transacao"].startswith("SIM-")
    with pytest.raises(ValueError, match="já pagou"):
        database.pagar_parte_racha(codigo, amigo, "pix")
    with pytest.raises(ValueError, match="já pagou"):
        database.sair_do_racha(codigo, amigo)

    visto = database.obter_racha(codigo, dono)
    assert (visto["total_pago"], visto["falta"], visto["sua_parte"]) == (50.0, 50.0, 50.0)
    assert [p["pago"] for p in visto["participantes"]] == [True]

    assert database.pagar_parte_racha(codigo, dono, "cartao")["quitado"] is True
    assert database.obter_racha(codigo, dono)["quitado"]
    titulos_gestor = [n["titulo"] for n in database.listar_notificacoes(racha["gestor_id"])]
    assert "Pagamento recebido" in titulos_gestor
    with pytest.raises(ValueError, match="pago por completo"):
        database.entrar_no_racha(codigo, racha["outro"])


def test_quem_nao_esta_no_racha_nao_paga_e_metodo_invalido(racha):
    with pytest.raises(ValueError, match="Entre no racha"):
        database.pagar_parte_racha(racha["codigo"], racha["outro"], "pix")
    with pytest.raises(ValueError, match="Pix ou cartão"):
        database.pagar_parte_racha(racha["codigo"], racha["amigo"], "boleto")


def test_cancelar_reserva_estorna_pagamentos(racha):
    database.pagar_parte_racha(racha["codigo"], racha["amigo"], "pix")
    ok, _ = database.cancelar_reserva(racha["reserva_id"], racha["jogador_id"])
    assert ok
    assert any(n["titulo"] == "Pagamento estornado" for n in database.listar_notificacoes(racha["amigo"]))
    assert database.obter_racha(racha["codigo"], racha["amigo"])["total_pago"] == 0


# --- Avaliações ------------------------------------------------------------------------------

def test_participante_do_racha_tambem_avalia_a_quadra(racha):
    assert database.partidas_para_avaliar(racha["amigo"]) == []  # o jogo ainda não aconteceu
    racha["relogio"]["agora"] += timedelta(hours=13)  # 20:00, a partida das 18:00 acabou

    pendentes = database.partidas_para_avaliar(racha["amigo"], racha["quadra_id"])
    assert [p["id"] for p in pendentes] == [racha["reserva_id"]]
    quadra = racha["quadra_id"]
    database.avaliar_quadra(quadra, racha["amigo"], 4, "Boa")
    database.avaliar_quadra(quadra, racha["jogador_id"], 5, "")
    database.avaliar_quadra(quadra, racha["amigo"], 3, "de novo")  # edita a nota
    with pytest.raises(ValueError, match="já jogou"):
        database.avaliar_quadra(quadra, racha["outro"], 1, "não jogou")

    resumo = database.resumo_avaliacoes(racha["quadra_id"])
    assert (resumo["total"], resumo["nota"], resumo["por_nota"][5], resumo["por_nota"][3]) == (2, "4,0", 1, 1)
    assert database.partidas_para_avaliar(racha["amigo"]) == []


# --- Bloqueios por horário -------------------------------------------------------------------

def _grade(banco):
    linhas = database.obter_grade_semana(banco["quadra_id"], banco["gestor_id"], banco["data"])
    return {(item["data"], item["hora"]): item for item in linhas}


def test_bloquear_varios_e_desbloquear_um_horario_do_meio(banco):
    data = banco["data"]
    banco["solicitar"]("19:00")
    bloqueados, pulados = database.bloquear_horarios(
        banco["quadra_id"], banco["gestor_id"],
        [(data, "17:00"), (data, "18:00"), (data, "19:00"), (data, "20:00")], "Manutenção",
    )
    assert (bloqueados, pulados) == (3, 1)  # 19:00 tem reserva
    faixas = [(b["hora_inicio"], b["hora_fim"]) for b in database.listar_bloqueios(banco["quadra_id"], banco["gestor_id"])]
    assert faixas == [("17:00", "19:00"), ("20:00", "21:00")]

    assert database.desbloquear_horarios(banco["quadra_id"], banco["gestor_id"], [(data, "17:00")]) == 1
    grade = _grade(banco)
    assert grade[(data, "17:00")]["livre"] and not grade[(data, "17:00")]["bloqueado"]
    assert grade[(data, "18:00")]["bloqueado"] and grade[(data, "18:00")]["motivo_bloqueio"] == "Manutenção"
    faixas = [(b["hora_inicio"], b["hora_fim"]) for b in database.listar_bloqueios(banco["quadra_id"], banco["gestor_id"])]
    assert faixas == [("18:00", "19:00"), ("20:00", "21:00")]


def test_bloqueio_em_lote_exige_dono(banco):
    outro = database.criar_usuario("outro_gestor", "senha-outro-gestor", "gestor")["id"]
    with pytest.raises(ValueError, match="não encontrada"):
        database.bloquear_horarios(banco["quadra_id"], outro, [(banco["data"], "10:00")], "Uso próprio")


# --- Cupons ----------------------------------------------------------------------------------

def test_cupom_da_desconto_so_na_faixa_e_volta_ao_cancelar(banco):
    cupom = database.criar_cupom(banco["gestor_id"], banco["quadra_id"], 20, "08:00", "12:00", 7, 1)
    assert cupom["codigo"].startswith("OCIOSO20-")
    assert database.previa_preco(banco["quadra_id"], banco["data"], "09:00", cupom["codigo"].lower())["total"] == 80.0
    with pytest.raises(ValueError, match="08:00 às 12:00"):
        database.previa_preco(banco["quadra_id"], banco["data"], "18:00", cupom["codigo"])

    reserva_id = database.solicitar_reserva(
        banco["quadra_id"], banco["jogador_id"], banco["dia"], banco["data"], "09:00", 10, cupom["codigo"]
    )[0]
    reserva = database.listar_reservas_jogador(banco["jogador_id"])[0]
    assert reserva["valor_total"] == 80.0
    with pytest.raises(ValueError, match="máximo"):
        banco["solicitar"]("10:00") and database.solicitar_reserva(
            banco["quadra_id"], banco["jogador_id"], banco["dia"], banco["data"], "11:00", 10, cupom["codigo"]
        )
    assert database.cupons_ativos_quadra(banco["quadra_id"]) == []  # esgotado

    database.cancelar_reserva(reserva_id, banco["jogador_id"])
    assert [c["codigo"] for c in database.cupons_ativos_quadra(banco["quadra_id"])] == [cupom["codigo"]]
    assert database.encerrar_cupom(cupom["id"], banco["gestor_id"])
    assert database.cupons_ativos_quadra(banco["quadra_id"]) == []


def test_cupom_avisa_jogadores_que_conhecem_a_quadra(banco):
    database.alternar_favorito(banco["jogador_id"], banco["quadra_id"])
    cupom = database.criar_cupom(banco["gestor_id"], banco["quadra_id"], 15, "13:00", "00:00", 3)
    assert cupom["avisados"] == 1
    aviso = database.listar_notificacoes(banco["jogador_id"])[0]
    assert "15%" in aviso["titulo"] and cupom["codigo"] in aviso["mensagem"] and "24:00" in aviso["mensagem"]


@pytest.mark.parametrize(
    ("argumentos", "mensagem"),
    [((60, "08:00", "10:00"), "5% a 50%"), ((10, "10:00", "08:00"), "depois do inicial")],
)
def test_cupom_valida_campos(banco, argumentos, mensagem):
    with pytest.raises(ValueError, match=mensagem):
        database.criar_cupom(banco["gestor_id"], banco["quadra_id"], *argumentos)


# --- Dashboard -------------------------------------------------------------------------------

def test_dashboard_mostra_uso_recebimentos_e_horarios_ociosos(racha):
    database.pagar_parte_racha(racha["codigo"], racha["amigo"], "pix")
    painel = database.dashboard_gestor(racha["gestor_id"])

    dia_semana = database.date.fromisoformat(racha["data"]).weekday()
    assert painel["mapa_uso"][(dia_semana, "18:00")] == 1
    hoje = next(item for item in painel["linha_tempo"] if item["data"] == racha["data"])
    assert (hoje["recebido"], hoje["previsto"]) == (50.0, 50.0)
    assert painel["a_receber"] == 50.0 and painel["recebido_14_dias"] == 50.0
    # Uma reserva em 14 dias de grade (08:00–23:00): o dia todo fica abaixo de 30%.
    faixa = painel["faixas_ociosas"][0]
    assert (faixa["hora_inicio"], faixa["hora_fim"], faixa["horarios"]) == ("08:00", "23:00", 15)
    assert faixa["taxa"] < 0.01

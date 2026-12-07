"""Testes de regressão dos bugs corrigidos na revisão do código."""

from datetime import timedelta

import pytest

import database


def _livre(banco, hora, data=None):
    with database.conectar() as conexao:
        return conexao.execute(
            "SELECT livre FROM horarios WHERE quadra_id = ? AND data = ? AND hora = ?",
            (banco["quadra_id"], data or banco["data"], hora),
        ).fetchone()["livre"]


def _avancar(banco, **delta):
    banco["relogio"]["agora"] = banco["relogio"]["agora"] + timedelta(**delta)


# --- Grade de horários --------------------------------------------------------------

def test_grade_que_atravessa_meia_noite_e_recusada(banco):
    with pytest.raises(ValueError, match="meia-noite"):
        database.gerar_grade_horarios(abertura="20:00", fechamento="02:00")


def test_fechamento_a_meia_noite_inclui_ultimo_horario(banco):
    grade = database.gerar_grade_horarios(abertura="20:00", fechamento="00:00", duracao_minutos=60)
    assert [slot["hora"] for slot in grade[0]["slots"]] == ["20:00", "21:00", "22:00", "23:00"]


def test_renovar_grade_nao_marca_horarios_passados_como_bloqueados(banco):
    _avancar(banco, hours=4)  # 11:00
    database.renovar_grade_horarios(forcar=True)

    semana = database.obter_grade_semana(banco["quadra_id"], banco["gestor_id"], banco["data"])
    slot_passado = next(item for item in semana if item["data"] == banco["data"] and item["hora"] == "08:00")
    assert slot_passado["bloqueado"] is False
    assert _livre(banco, "08:00") == 1
    quadra = database.obter_quadra(banco["quadra_id"])
    hoje = next(dia for dia in quadra["grade_horarios"] if dia["data"] == banco["data"])
    assert not next(slot for slot in hoje["slots"] if slot["hora"] == "08:00")["livre"]


def test_ocupacao_considera_dias_anteriores(banco):
    reserva_id = banco["solicitar"]("18:00")[0]
    assert database.responder_reserva(reserva_id, banco["gestor_id"], True)
    _avancar(banco, days=2)
    database.renovar_grade_horarios(forcar=True)

    # Grade 08:00–23:00 = 15 horários por dia: os de anteontem e ontem continuam guardados.
    hoje = database.agora_local().date()
    with database.conectar() as conexao:
        passados = conexao.execute(
            "SELECT COUNT(*) FROM horarios WHERE quadra_id = ? AND data < ?",
            (banco["quadra_id"], hoje.isoformat()),
        ).fetchone()[0]
    assert passados == 30


# --- Usuários ---------------------------------------------------------------------

def test_senha_e_comparada_exatamente(banco):
    database.criar_usuario("com_espaco", " senha com espaco ", "jogador")
    assert database.autenticar_usuario("com_espaco", " senha com espaco ")
    assert database.autenticar_usuario("com_espaco", "senha com espaco") is None


def test_tipo_de_conta_invalido_tem_mensagem_propria(banco):
    with pytest.raises(ValueError, match="Tipo de conta inválido"):
        database.criar_usuario("usuario_novo", "senha-valida", "admin")


# --- Reservas ---------------------------------------------------------------------

def test_pedido_pendente_expira_e_nao_pode_ser_aceito_depois(banco):
    reserva_id = banco["solicitar"]("08:00")[0]
    _avancar(banco, hours=2)  # 09:00, o horário já começou

    assert not database.responder_reserva(reserva_id, banco["gestor_id"], True)
    assert database.listar_reservas_pendentes(banco["gestor_id"]) == []

    database.renovar_grade_horarios(forcar=True)
    reserva = next(r for r in database.listar_reservas_jogador(banco["jogador_id"]) if r["id"] == reserva_id)
    assert reserva["status"] == "recusada"
    assert any(n["titulo"] == "Pedido expirado" for n in database.listar_notificacoes(banco["jogador_id"]))


def test_excluir_quadra_cancela_reservas_e_preserva_historico(banco):
    reserva_id = banco["solicitar"]("18:00")[0]

    assert database.excluir_quadra(banco["quadra_id"], banco["gestor_id"])

    reservas = database.listar_reservas_jogador(banco["jogador_id"])
    assert [(r["id"], r["status"]) for r in reservas] == [(reserva_id, "cancelada")]
    assert database.obter_quadra(banco["quadra_id"]) is None
    assert banco["quadra_id"] not in [q["id"] for q in database.listar_quadras()]
    assert not database.excluir_quadra(banco["quadra_id"], banco["gestor_id"])


# --- Bloqueios --------------------------------------------------------------------

def test_bloqueio_ate_meia_noite_e_desbloqueio_respeita_outro_bloqueio(banco):
    database.configurar_horarios(banco["quadra_id"], banco["gestor_id"], "08:00", "00:00", 60)
    primeiro = database.criar_bloqueio(
        banco["quadra_id"], banco["gestor_id"], banco["data"], "22:00", "00:00", "Manutenção"
    )
    segundo = database.criar_bloqueio(
        banco["quadra_id"], banco["gestor_id"], banco["data"], "23:00", "00:00", "Uso próprio"
    )
    assert _livre(banco, "23:00") == 0

    semana = database.obter_grade_semana(banco["quadra_id"], banco["gestor_id"], banco["data"])
    slot = next(item for item in semana if item["data"] == banco["data"] and item["hora"] == "23:00")
    assert slot["bloqueado"] is True

    assert database.remover_bloqueio(primeiro, banco["gestor_id"])
    assert _livre(banco, "22:00") == 1
    assert _livre(banco, "23:00") == 0  # Ainda coberto pelo segundo bloqueio.
    assert database.remover_bloqueio(segundo, banco["gestor_id"])
    assert _livre(banco, "23:00") == 1


# --- Avaliações -------------------------------------------------------------------

def test_quadra_sem_avaliacao_tem_nota_zero(banco):
    quadra = database.obter_quadra(banco["quadra_id"])
    assert (quadra["nota"], quadra["total_avaliacoes"], quadra["estrelas"]) == ("0,0", 0, 0)


def test_gestor_so_lista_as_proprias_quadras(banco):
    outro = database.criar_usuario("outro_gestor", "senha-outro-gestor", "gestor")
    outra_quadra = database.inserir_quadra(
        {"nome": "Quadra do Outro", "preco_hora": 50.0, "categorias": ["Areia"],
         "endereco": "Rua B", "descricao": "", "duracao_slot": 60},
        outro["id"],
    )
    ids = lambda owner_id=None: {q["id"] for q in database.listar_quadras(owner_id=owner_id)}
    assert ids() == {banco["quadra_id"], outra_quadra}  # jogador vê todas
    assert ids(banco["gestor_id"]) == {banco["quadra_id"]}
    assert ids(outro["id"]) == {outra_quadra}

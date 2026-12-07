"""Testes do ciclo principal de reserva e das permissões do gestor."""

import pytest

import database


def _livre(banco, data, hora):
    with database.conectar() as conexao:
        return conexao.execute(
            "SELECT livre FROM horarios WHERE quadra_id = ? AND data = ? AND hora = ?",
            (banco["quadra_id"], data, hora),
        ).fetchone()["livre"]


def test_dois_jogadores_nao_reservam_o_mesmo_horario(banco):
    outro_jogador = database.criar_usuario(
        "jogador_dois", "senha-jogador-dois", "jogador", "Outro Jogador"
    )

    primeira = banco["solicitar"]("18:00")
    segunda = banco["solicitar"]("18:00", jogador_id=outro_jogador["id"])

    assert primeira is not None
    assert segunda is None
    assert _livre(banco, banco["data"], "18:00") == 0


def test_recusa_libera_horario_e_aceite_mantem_ocupado(banco):
    reserva_recusada = banco["solicitar"]("18:00")[0]
    assert database.responder_reserva(reserva_recusada, banco["gestor_id"], False)
    assert _livre(banco, banco["data"], "18:00") == 1

    reserva_aceita = banco["solicitar"]("18:00")[0]
    assert database.responder_reserva(reserva_aceita, banco["gestor_id"], True)
    assert _livre(banco, banco["data"], "18:00") == 0


def test_cancelamento_de_reserva_aceita_com_menos_de_duas_horas_e_negado(banco):
    reserva_id = banco["solicitar"]("08:00")[0]
    assert database.responder_reserva(reserva_id, banco["gestor_id"], True)

    sucesso, mensagem = database.cancelar_reserva(reserva_id, banco["jogador_id"])

    assert not sucesso
    assert "2 horas" in mensagem
    assert _livre(banco, banco["data"], "08:00") == 0


def test_cancelamento_de_reserva_aceita_com_mais_de_duas_horas_libera(banco):
    reserva_id = banco["solicitar"]("12:00")[0]
    assert database.responder_reserva(reserva_id, banco["gestor_id"], True)
    banco["relogio"]["agora"] = banco["relogio"]["agora"].replace(hour=8)

    sucesso, _ = database.cancelar_reserva(reserva_id, banco["jogador_id"])

    assert sucesso
    assert _livre(banco, banco["data"], "12:00") == 1


def test_cancelamento_de_reserva_pendente_nao_depende_da_antecedencia(banco):
    reserva_id = banco["solicitar"]("08:00")[0]

    sucesso, _ = database.cancelar_reserva(reserva_id, banco["jogador_id"])

    assert sucesso
    assert _livre(banco, banco["data"], "08:00") == 1


def test_gestor_nao_pode_operar_na_quadra_de_outro_gestor(banco):
    outro_gestor = database.criar_usuario(
        "gestor_dois", "senha-gestor-dois", "gestor", "Outro Gestor"
    )
    reserva_id = banco["solicitar"]("18:00")[0]
    dados = {
        "nome": "Tentativa de alteração",
        "preco_hora": 150,
        "categorias": ["Salão"],
        "endereco": "Outro endereço",
        "descricao": "Não deve ser salvo",
        "foto_url": "",
        "comodidades": [],
        "confirmacao_automatica": False,
    }

    assert not database.responder_reserva(reserva_id, outro_gestor["id"], True)
    assert not database.atualizar_quadra(banco["quadra_id"], outro_gestor["id"], dados)
    assert not database.excluir_quadra(banco["quadra_id"], outro_gestor["id"])
    assert not database.configurar_horarios(
        banco["quadra_id"], outro_gestor["id"], "09:00", "22:00", 60
    )
    with database.conectar() as conexao:
        quadra = conexao.execute(
            "SELECT nome FROM quadras WHERE id = ?", (banco["quadra_id"],)
        ).fetchone()
    assert quadra["nome"] == "Quadra de Teste"


def test_configurar_horarios_recusa_reserva_ativa_fora_da_nova_grade(banco):
    banco["solicitar"]("21:00")

    with pytest.raises(ValueError, match="reservas ativas fora do novo horário"):
        database.configurar_horarios(
            banco["quadra_id"], banco["gestor_id"], "08:00", "20:00", 60
        )


def test_nao_e_possivel_reservar_horario_que_ja_passou(banco):
    banco["relogio"]["agora"] = banco["relogio"]["agora"].replace(hour=10)

    assert banco["solicitar"]("09:00") is None
    assert _livre(banco, banco["data"], "09:00") == 1

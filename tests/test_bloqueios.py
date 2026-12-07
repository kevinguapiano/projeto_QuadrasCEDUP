"""Testes para bloqueios de agenda de quadras."""

import pytest

import database


def _livre(banco, hora):
    with database.conectar() as conexao:
        return conexao.execute(
            "SELECT livre FROM horarios WHERE quadra_id = ? AND data = ? AND hora = ?",
            (banco["quadra_id"], banco["data"], hora),
        ).fetchone()["livre"]


def test_bloqueio_recusa_reserva_ativa_e_desbloquear_libera_slots(banco):
    reserva_id = banco["solicitar"]("18:00")[0]

    with pytest.raises(ValueError, match="reservas pendentes ou aceitas"):
        database.criar_bloqueio(
            banco["quadra_id"], banco["gestor_id"], banco["data"],
            "18:00", "20:00", "Manutenção",
        )

    assert database.cancelar_reserva(reserva_id, banco["jogador_id"])[0]
    bloqueio_id = database.criar_bloqueio(
        banco["quadra_id"], banco["gestor_id"], banco["data"],
        "18:00", "20:00", "Manutenção",
    )
    assert bloqueio_id
    assert _livre(banco, "18:00") == 0
    assert _livre(banco, "19:00") == 0
    assert database.remover_bloqueio(bloqueio_id, banco["gestor_id"])
    assert _livre(banco, "18:00") == 1
    assert _livre(banco, "19:00") == 1

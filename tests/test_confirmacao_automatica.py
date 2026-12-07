"""Testes para aprovação automática de reservas."""

import database


def test_confirmacao_automatica_aceita_e_notifica_jogador_e_gestor(banco):
    with database.conectar() as conexao:
        conexao.execute(
            "UPDATE quadras SET confirmacao_automatica = 1 WHERE id = ?",
            (banco["quadra_id"],),
        )

    resultado = banco["solicitar"]("18:00")

    assert resultado is not None
    reserva_id, confirmada = resultado
    assert confirmada
    with database.conectar() as conexao:
        reserva = conexao.execute(
            "SELECT status FROM reservas WHERE id = ?", (reserva_id,)
        ).fetchone()
    notificacoes_jogador = database.listar_notificacoes(banco["jogador_id"])
    notificacoes_gestor = database.listar_notificacoes(banco["gestor_id"])
    assert reserva["status"] == "aceita"
    assert any(n["titulo"] == "Reserva confirmada" for n in notificacoes_jogador)
    assert any(n["titulo"] == "Nova reserva confirmada" for n in notificacoes_gestor)

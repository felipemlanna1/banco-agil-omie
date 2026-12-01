import pytest

from banco_agil.guardas_ia import resposta_autorizada, sanear_mensagem


def test_pergunta_sobre_cpf_continua_compreensivel_para_o_modelo():
    assert sanear_mensagem("Olá, como posso descobrir qual é o meu CPF?", "cpf") == (
        "Olá, como posso descobrir qual é o meu CPF?"
    )


def test_mensagem_livre_omite_identificadores_e_segredos_declarados():
    texto = (
        "Meu CPF é 012 345 678 99, nasci em 20 de maio de 1990. "
        "Me chamo Maria Exemplo, contato pessoa@example.com e (11) 91234-5678. "
        "Minha senha: segredo fictício."
    )

    mensagem = sanear_mensagem(texto, "assunto")

    for dado in ("012", "345", "maio", "1990", "Maria", "example.com", "91234", "segredo fictício"):
        assert dado not in mensagem
    assert "[dado omitido]" in mensagem


@pytest.mark.parametrize("etapa", ["valor", "renda", "emprego", "despesas", "dependentes", "dividas"])
def test_resposta_da_etapa_privada_nao_e_encaminhada(etapa):
    assert sanear_mensagem("Informação privada de teste", etapa) == "[resposta a uma etapa de dados omitida]"


def test_sanitizacao_limita_tamanho_sem_expor_identificador_parcial():
    mensagem = sanear_mensagem(f"{'a' * 799} 012.345.678-99", "assunto")

    assert len(mensagem) <= 800
    assert "012" not in mensagem


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "Seu CPF é 012.345.678-99.",
        "Seu CPF é 012 345 678 99.",
        "Você nasceu em 20/05/1990.",
        "Converse com pessoa@example.com.",
        "Leia aqui: https://example.com.",
        "Leia no site exemplo.com.br.",
        "O limite vigente é R$ 1.000,00.",
        "Seu pedido foi aprovado.",
        "Dados confirmados.",
        "O limite foi alterado.",
        "A transferência foi concluída.",
        "Acessei seu CPF no cadastro.",
        "Consultei sua cotação.",
    ],
)
def test_saida_sem_fatos_nao_afirma_acesso_ou_resultado_privado(texto):
    assert not resposta_autorizada(texto, ())


def test_saida_reproduz_apenas_os_numeros_autorizados_pelo_resultado():
    fatos = ("Limite vigente da própria conta, consultado com autorização: R$ 1.000,00.",)
    assert resposta_autorizada("Seu limite disponível é R$ 1.000,00. Posso explicar como funciona?", fatos)
    assert resposta_autorizada("Consultei seu limite, que está em R$ 1.000,00.", fatos)
    assert not resposta_autorizada("Consultei seus dados. Seu limite é R$ 1.000,00.", fatos)
    assert not resposta_autorizada("Seu limite disponível é R$ 999,00.", fatos)
    assert not resposta_autorizada("Seu limite já foi aumentado. Agora é R$ 1.000,00.", fatos)
    assert not resposta_autorizada("Seu limite disponível é R$ 1.000,00, com 5% de taxa.", fatos)
    assert not resposta_autorizada("Você tem limite disponível.", fatos)


def test_recusa_autorizada_nao_pode_virar_aprovacao():
    fatos = ("Seu pedido não foi aprovado.",)
    assert resposta_autorizada("Seu pedido não foi aprovado neste momento.", fatos)
    assert not resposta_autorizada("Seu pedido foi aprovado.", fatos)


def test_saida_preserva_par_horario_e_fonte_da_cotacao():
    fatos = ("Cotação USD/BRL: R$ 5,2107.", "Atualização: 01/12/2026 às 11:34:58. Fonte: AwesomeAPI.")
    texto = "A cotação USD/BRL é R$ 5,2107. A AwesomeAPI atualizou em 01/12/2026 às 11:34:58."

    assert resposta_autorizada(texto, fatos)
    assert not resposta_autorizada(texto.replace("USD/BRL", "EUR/BRL"), fatos)
    assert not resposta_autorizada(texto.replace("5,2107", "5,2100"), fatos)
    assert not resposta_autorizada(texto.replace("11:34:58", "11:58:34"), fatos)
    assert not resposta_autorizada(texto.replace("AwesomeAPI", "outra fonte"), fatos)


def test_saida_recusa_documento_mesmo_que_incluido_por_engano_nos_fatos():
    assert not resposta_autorizada("Seu CPF é 012.345.678-99.", ("CPF: 012.345.678-99",))


def test_saida_aceita_acolhimento_e_negativa_de_consulta():
    assert resposta_autorizada("Recebi sua mensagem. Não consultei seu CPF.", ("Nenhum dado foi consultado.",))

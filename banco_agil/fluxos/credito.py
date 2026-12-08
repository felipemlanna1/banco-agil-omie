"""Consulta de limite, pedidos de aumento e entrevista de crédito."""

from decimal import Decimal

from langgraph.runtime import Runtime

from banco_agil.entrada_estruturada import CampoMonetario, propor_valor_mensal, propor_vinculo
from banco_agil.fluxos.entrada import orientar_privacidade, resposta_sim_nao
from banco_agil.fluxos.estado import (
    ERRO_BASE,
    MAIS_OPCOES,
    Atualizacao,
    EstadoTurno,
    Etapa,
    Fase,
    Ferramentas,
    Sessao,
    avancar,
    responder_por_regra,
)
from banco_agil.linguagem import (
    dependentes_na_entrevista,
    emprego_na_entrevista,
    pedido_de_aumento,
    texto_simples,
    valor_na_etapa,
)
from banco_agil.negocio import BancoCsv, DadosIndisponiveis, ScoreAlterado, calcular_score


PERGUNTA_VALOR = (
    "Qual limite total você gostaria de ter? Informe o valor em reais, por exemplo R$ 3.000,00."
)
ERRO_VALOR = "Preciso de um valor válido em reais para o novo limite total, como R$ 3.000,00."
ETAPAS_CREDITO = frozenset({Etapa.VALOR, Etapa.CONFIRMAR_VALOR, Etapa.CONVITE, Etapa.REANALISE})
PERGUNTAS_ENTREVISTA = {
    Etapa.RENDA: "Qual é sua renda mensal em reais?",
    Etapa.EMPREGO: "Qual é o seu tipo de emprego: formal, autônomo ou desempregado?",
    Etapa.DESPESAS: "Qual é o total de suas despesas fixas mensais em reais?",
    Etapa.DEPENDENTES: "Quantos dependentes você tem? Informe um número inteiro a partir de zero.",
    Etapa.DIVIDAS: "Você tem dívidas ativas? Responda sim ou não.",
}
ORIENTACOES_ENTREVISTA = {
    Etapa.RENDA: (
        "Não consegui interpretar a renda. Envie um único valor de renda mensal em reais, "
        "como R$ 4.500,00 ou 4,5 mil."
    ),
    Etapa.EMPREGO: (
        "Preciso saber seu vínculo de trabalho. Por exemplo, CLT é formal e MEI é autônomo. "
        "Qual opção se aplica a você: formal, autônomo ou desempregado?"
    ),
    Etapa.DESPESAS: (
        "Some suas despesas fixas mensais e envie só o total em reais, como R$ 1.800,00. "
        "Se não tiver despesas fixas, informe 0."
    ),
    Etapa.DEPENDENTES: "Informe uma quantidade inteira de dependentes, como 2, ou 0 se não tiver.",
    Etapa.DIVIDAS: (
        "Preciso confirmar se há dívidas em aberto. " + PERGUNTAS_ENTREVISTA[Etapa.DIVIDAS]
    ),
}
_CONFIRMACOES_ENTREVISTA = frozenset(
    {"sim", "confirmo", "sim confirmo", "sim, confirmo", "isso mesmo"}
)


def resposta_sobre_dividas(mensagem: str) -> bool | None:
    texto = texto_simples(mensagem)
    if texto in {
        "sim",
        "tenho",
        "sim, tenho",
        "tenho dividas",
        "tenho dividas ativas",
        "tenho uma divida",
    }:
        return True
    if texto in {
        "nao",
        "nao tenho",
        "nao, nao tenho",
        "nao tenho dividas",
        "nao tenho dividas ativas",
        "sem dividas",
        "estou sem dividas",
        "nao tenho nenhuma divida",
    }:
        return False
    return None


def reais(valor: Decimal) -> str:
    formatado = f"{valor:,.2f}".translate(str.maketrans({",": ".", ".": ","}))
    return f"R$ {formatado}"


def pedir_confirmacao_do_valor(sessao: Sessao, valor: Decimal) -> Atualizacao:
    return responder_por_regra(
        Fase.CREDITO,
        {**sessao, "etapa": Etapa.CONFIRMAR_VALOR, "limite_pendente": valor},
        f"Você confirma a solicitação de um limite total de {reais(valor)}? Responda sim ou não.",
    )


def confirmar_valor(estado: EstadoTurno, banco: BancoCsv) -> Atualizacao:
    sessao = estado["contexto"]
    valor = sessao.get("limite_pendente")
    if valor is None:
        return responder_por_regra(Fase.CREDITO, {**sessao, "etapa": Etapa.VALOR}, PERGUNTA_VALOR)
    mensagem = estado["mensagem"]
    escolha = resposta_sim_nao(mensagem, Etapa.CONFIRMAR_VALOR)
    if escolha is False:
        return responder_por_regra(
            Fase.CREDITO,
            {"cpf": sessao["cpf"], "etapa": Etapa.ASSUNTO},
            "Tudo bem. Nenhum pedido foi registrado. Se quiser, posso ajudar com outro assunto.",
        )
    texto = texto_simples(mensagem)
    inicio, _, restante = texto.partition(" ")
    confirma_pedido = inicio.rstrip(",") == "sim"
    pedido = pedido_de_aumento(restante if confirma_pedido else texto)
    if escolha is True or texto in {"confirmo", "pode registrar"}:
        return registrar_pedido(estado, banco, valor)
    if pedido and pedido["valor"] is None:
        if confirma_pedido:
            return registrar_pedido(estado, banco, valor)
        return pedir_confirmacao_do_valor(sessao, valor)
    try:
        valor_corrigido = valor_na_etapa(pedido["valor"] if pedido else mensagem, "valor")
    except ValueError:
        return responder_por_regra(
            Fase.CREDITO,
            sessao,
            "Para corrigir o pedido, envie um único valor em reais, como R$ 3.000,00. "
            f"Se preferir manter {reais(valor)}, pode confirmar esse valor ou cancelar.",
        )
    if confirma_pedido and valor_corrigido == valor:
        return registrar_pedido(estado, banco, valor)
    return pedir_confirmacao_do_valor(sessao, valor_corrigido)


def registrar_pedido(estado: EstadoTurno, banco: BancoCsv, valor: Decimal) -> Atualizacao:
    sessao = estado["contexto"]
    livre = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
    try:
        if sessao.get("etapa") == Etapa.REANALISE and "score_pendente" in sessao:
            pedido = banco.solicitar_aumento(
                sessao["cpf"], valor, score_esperado=sessao["score_pendente"]
            )
        else:
            pedido = banco.solicitar_aumento(sessao["cpf"], valor)
    except ScoreAlterado as erro:
        return responder_por_regra(
            Fase.CREDITO,
            {**sessao, "score_pendente": erro.score_atual},
            f"Seu score mudou para {erro.score_atual} desde a última pergunta. Quer reanalisar o pedido de {reais(valor)} com esse score? Responda sim ou não.",
        )
    except ValueError:
        return responder_por_regra(
            Fase.CREDITO,
            {**livre, "etapa": Etapa.VALOR},
            "O valor precisa ser maior que o limite vigente. Qual será o novo limite total?",
        )
    except DadosIndisponiveis:
        return responder_por_regra(
            Fase.CREDITO,
            sessao,
            f"{ERRO_BASE} Não consegui confirmar o resultado do pedido. Tente repetir esta etapa em instantes.",
        )
    if pedido.status == "aprovado":
        return responder_por_regra(
            Fase.CREDITO,
            livre,
            f"Seu pedido foi aprovado. Seu novo limite é {reais(pedido.novo_limite)}. Posso ajudar com algo mais?",
        )
    return responder_por_regra(
        Fase.CREDITO,
        {**livre, "etapa": Etapa.CONVITE, "limite_pendente": valor},
        f"Seu pedido de {reais(valor)} foi rejeitado para o score atual. Posso fazer uma breve entrevista para atualizar seu score. Você quer continuar? Responda sim ou não.",
    )


def responder_credito(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    sessao = estado["contexto"]
    if not sessao.get("cpf"):
        return orientar_privacidade(estado)
    banco = runtime.context.banco
    etapa = sessao.get("etapa")
    mensagem = estado["mensagem"]

    if etapa == Etapa.CONFIRMAR_VALOR:
        return confirmar_valor(estado, banco)

    if etapa == Etapa.VALOR:
        pedido = pedido_de_aumento(mensagem)
        if pedido and pedido["valor"] is None:
            return responder_por_regra(Fase.CREDITO, sessao, PERGUNTA_VALOR)
        try:
            valor = valor_na_etapa(pedido["valor"] if pedido else mensagem, "valor")
        except ValueError:
            return responder_por_regra(Fase.CREDITO, sessao, ERRO_VALOR)
        if pedido:
            return pedir_confirmacao_do_valor(sessao, valor)
        return registrar_pedido(estado, banco, valor)

    if etapa in {Etapa.CONVITE, Etapa.REANALISE}:
        escolha = resposta_sim_nao(mensagem, etapa)
        if escolha is None:
            assunto = "da entrevista" if etapa == Etapa.CONVITE else "da reanálise"
            return responder_por_regra(
                Fase.CREDITO,
                sessao,
                f"Preciso da sua confirmação antes {assunto}. Responda sim para continuar ou não para voltar às opções.",
            )
        if not escolha:
            return responder_por_regra(
                Fase.CREDITO,
                {"cpf": sessao["cpf"], "etapa": Etapa.ASSUNTO},
                f"Tudo bem. {MAIS_OPCOES}",
            )
        if etapa == Etapa.CONVITE:
            return {"destino": "entrevista", "acao": "iniciar_entrevista"}
        return registrar_pedido(estado, banco, sessao["limite_pendente"])

    if estado.get("acao") == "solicitar_aumento":
        if "limite_pendente" in sessao:
            return pedir_confirmacao_do_valor(sessao, sessao["limite_pendente"])
        return responder_por_regra(Fase.CREDITO, {**sessao, "etapa": Etapa.VALOR}, PERGUNTA_VALOR)

    if estado.get("acao") == "corrigir_valor_do_pedido":
        return responder_por_regra(Fase.CREDITO, {**sessao, "etapa": Etapa.VALOR}, ERRO_VALOR)

    try:
        limite = banco.consultar_limite(sessao["cpf"])
    except DadosIndisponiveis:
        return responder_por_regra(
            Fase.CREDITO,
            sessao,
            f"{ERRO_BASE} Tente consultar seu limite novamente em instantes.",
        )
    return avancar(
        Fase.CREDITO,
        sessao,
        f"Seu limite vigente é {reais(limite)}. Posso ajudar com algo mais?",
        fatos=(f"Limite vigente da própria conta, consultado com autorização: {reais(limite)}.",),
    )


def _receber_valor_mensal(
    mensagem: str, sessao: Sessao, campo: CampoMonetario
) -> Decimal | Atualizacao:
    pendente = sessao.pop("valor_entrevista_pendente", None)
    if "?" in mensagem:
        raise ValueError("Valor não declarado.")
    if pendente is not None and texto_simples(mensagem) in _CONFIRMACOES_ENTREVISTA:
        return pendente
    try:
        return valor_na_etapa(mensagem, campo)
    except ValueError:
        proposta = propor_valor_mensal(mensagem, campo)
        if proposta is None:
            raise
    sessao["valor_entrevista_pendente"] = proposta
    descricao = "sua renda mensal" if campo == "renda" else "o total das suas despesas mensais"
    return responder_por_regra(
        Fase.ENTREVISTA,
        sessao,
        f"Entendi {descricao} como {reais(proposta)}. Você confirma? "
        "Para corrigir, informe o valor correto.",
        origem="ia_local_e_regras",
    )


def responder_entrevista(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    sessao = estado["contexto"].copy()
    if not sessao.get("cpf"):
        return orientar_privacidade(estado)
    mensagem = estado["mensagem"].strip()
    etapa = sessao.get("etapa", Etapa.RENDA)
    if estado.get("acao") == "iniciar_entrevista":
        return responder_por_regra(
            Fase.ENTREVISTA,
            {**sessao, "etapa": Etapa.RENDA},
            f"Vamos começar. {PERGUNTAS_ENTREVISTA[Etapa.RENDA]}",
        )

    try:
        if etapa in {Etapa.RENDA, Etapa.DESPESAS}:
            campo: CampoMonetario = "renda" if etapa == Etapa.RENDA else "despesas"
            valor = _receber_valor_mensal(mensagem, sessao, campo)
            if isinstance(valor, dict):
                return valor
            sessao[campo] = valor
            proxima = Etapa.EMPREGO if etapa == Etapa.RENDA else Etapa.DEPENDENTES
        elif etapa == Etapa.EMPREGO:
            sugestao = sessao.pop("emprego_pendente", None)
            if "?" in mensagem:
                raise ValueError("Vínculo não declarado")
            if sugestao and texto_simples(mensagem) in _CONFIRMACOES_ENTREVISTA:
                sessao["emprego"] = sugestao
            else:
                try:
                    sessao["emprego"] = emprego_na_entrevista(mensagem)
                except ValueError:
                    if not (sugestao := propor_vinculo(mensagem)):
                        raise
                    sessao["emprego_pendente"] = sugestao
                    return responder_por_regra(
                        Fase.ENTREVISTA,
                        sessao,
                        f"Entendi seu vínculo como «{sugestao}». Você confirma? "
                        "Se precisar corrigir, informe a categoria que se aplica a você.",
                        origem="ia_local_e_regras",
                    )
            proxima = Etapa.DESPESAS
        elif etapa == Etapa.DEPENDENTES:
            sessao["dependentes"] = dependentes_na_entrevista(mensagem)
            proxima = Etapa.DIVIDAS
        else:
            tem_dividas = resposta_sobre_dividas(mensagem)
            if tem_dividas is None:
                raise ValueError("Resposta inválida")
            score = calcular_score(
                sessao["renda"],
                sessao["emprego"],
                sessao["despesas"],
                sessao["dependentes"],
                tem_dividas,
            )
            runtime.context.banco.atualizar_score(sessao["cpf"], score)
            limite = sessao["limite_pendente"]
            return responder_por_regra(
                Fase.CREDITO,
                {
                    "cpf": sessao["cpf"],
                    "etapa": Etapa.REANALISE,
                    "limite_pendente": limite,
                    "score_pendente": score,
                },
                f"Entrevista concluída. Seu score foi atualizado para {score}. Quer reanalisar o pedido de {reais(limite)} com o novo score? Responda sim ou não.",
            )
    except ValueError:
        return responder_por_regra(Fase.ENTREVISTA, sessao, ORIENTACOES_ENTREVISTA[etapa])
    except DadosIndisponiveis:
        return responder_por_regra(
            Fase.ENTREVISTA,
            sessao,
            f"{ERRO_BASE} Pode reenviar a última resposta em instantes?",
        )

    sessao["etapa"] = proxima
    return responder_por_regra(Fase.ENTREVISTA, sessao, PERGUNTAS_ENTREVISTA[proxima])

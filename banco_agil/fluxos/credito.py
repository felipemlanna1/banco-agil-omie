"""Consulta de limite, pedidos de aumento e entrevista de crédito."""

from decimal import Decimal

from langgraph.runtime import Runtime

from banco_agil.fluxos.entrada import orientar_privacidade, resposta_sim_nao
from banco_agil.fluxos.estado import (
    ERRO_BASE,
    MAIS_OPCOES,
    TAREFAS_DA_ETAPA,
    Atualizacao,
    EstadoTurno,
    Etapa,
    Fase,
    Ferramentas,
    Sessao,
    avancar,
    responder_por_regra,
)
from banco_agil.linguagem import dependentes_na_entrevista, emprego_na_entrevista, texto_simples, valor_na_etapa
from banco_agil.negocio import BancoCsv, DadosIndisponiveis, ScoreAlterado, calcular_score


PERGUNTA_VALOR = "Qual limite total você gostaria de ter? Informe o valor em reais, por exemplo R$ 3.000,00."
ETAPAS_CREDITO = frozenset({Etapa.VALOR, Etapa.CONVITE, Etapa.REANALISE})
PERGUNTAS_ENTREVISTA = {
    Etapa.RENDA: "Qual é sua renda mensal em reais?",
    Etapa.EMPREGO: "Qual é o seu tipo de emprego: formal, autônomo ou desempregado?",
    Etapa.DESPESAS: "Qual é o total de suas despesas fixas mensais em reais?",
    Etapa.DEPENDENTES: "Quantos dependentes você tem? Informe um número inteiro a partir de zero.",
    Etapa.DIVIDAS: "Você tem dívidas ativas? Responda sim ou não.",
}


def resposta_sobre_dividas(mensagem: str) -> bool | None:
    texto = texto_simples(mensagem)
    if texto in {"sim", "tenho", "sim, tenho", "tenho dividas", "tenho dividas ativas", "tenho uma divida"}:
        return True
    if texto in {"nao", "nao tenho", "nao, nao tenho", "nao tenho dividas", "nao tenho dividas ativas", "sem dividas",
                 "estou sem dividas", "nao tenho nenhuma divida"}:
        return False
    return None


def reais(valor: Decimal) -> str:
    formatado = f"{valor:,.2f}".translate(str.maketrans({",": ".", ".": ","}))
    return f"R$ {formatado}"


def registrar_pedido(estado: EstadoTurno, banco: BancoCsv, valor: Decimal) -> Atualizacao:
    sessao = estado["contexto"]
    livre = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
    try:
        if sessao.get("etapa") == Etapa.REANALISE and "score_pendente" in sessao:
            pedido = banco.solicitar_aumento(sessao["cpf"], valor, score_esperado=sessao["score_pendente"])
        else:
            pedido = banco.solicitar_aumento(sessao["cpf"], valor)
    except ScoreAlterado as erro:
        return avancar(
            Fase.CREDITO, {**sessao, "score_pendente": erro.score_atual},
            f"Seu score mudou para {erro.score_atual} desde a última pergunta. Quer reanalisar o pedido de {reais(valor)} com esse score? Responda sim ou não.",
            fatos=(f"Score atual: {erro.score_atual}. Valor da solicitação: {reais(valor)}. Peça confirmação antes de reanalisar.",),
        )
    except ValueError:
        return avancar(Fase.CREDITO, {**livre, "etapa": Etapa.VALOR}, "O valor precisa ser maior que o limite vigente. Qual será o novo limite total?")
    except DadosIndisponiveis:
        return responder_por_regra(
            Fase.CREDITO, sessao,
            f"{ERRO_BASE} Não consegui confirmar o resultado do pedido. Tente repetir esta etapa em instantes.",
        )
    if pedido.status == "aprovado":
        return avancar(
            Fase.CREDITO, livre,
            f"Seu pedido foi aprovado. Seu novo limite é {reais(pedido.novo_limite)}. Posso ajudar com algo mais?",
            fatos=(f"Pedido aprovado. Novo limite: {reais(pedido.novo_limite)}.",),
        )
    return avancar(
        Fase.CREDITO, {**livre, "etapa": Etapa.CONVITE, "limite_pendente": valor},
        f"Seu pedido de {reais(valor)} foi rejeitado para o score atual. Posso fazer uma breve entrevista para atualizar seu score. Você quer continuar? Responda sim ou não.",
        fatos=(f"Pedido rejeitado para o score atual: valor solicitado {reais(valor)}. Ofereça a entrevista opcional e aguarde confirmação.",),
    )


def responder_credito(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    sessao = estado["contexto"]
    if not sessao.get("cpf"):
        return orientar_privacidade(estado)
    banco = runtime.context.banco
    etapa = sessao.get("etapa")
    mensagem = estado["mensagem"]

    if etapa == Etapa.VALOR:
        try:
            valor = valor_na_etapa(mensagem, "valor")
        except ValueError:
            return avancar(
                Fase.CREDITO, sessao, "Não consegui interpretar o valor. Pode informar só o novo limite em reais, como R$ 3.000,00?",
                fatos=("A entrada não foi aceita como valor de limite. Peça novamente o valor total desejado em reais.",),
            )
        return registrar_pedido(estado, banco, valor)

    if etapa in {Etapa.CONVITE, Etapa.REANALISE}:
        escolha = resposta_sim_nao(mensagem, etapa)
        if escolha is None:
            assunto = "da entrevista" if etapa == Etapa.CONVITE else "da reanálise"
            return avancar(Fase.CREDITO, sessao, f"Preciso da sua confirmação antes {assunto}. Responda sim para continuar ou não para voltar às opções.")
        if not escolha:
            return avancar(Fase.CREDITO, {"cpf": sessao["cpf"], "etapa": Etapa.ASSUNTO}, f"Tudo bem. {MAIS_OPCOES}")
        if etapa == Etapa.CONVITE:
            return {"destino": "entrevista", "acao": "iniciar_entrevista"}
        return registrar_pedido(estado, banco, sessao["limite_pendente"])

    if estado.get("acao") == "solicitar_aumento":
        return avancar(Fase.CREDITO, {**sessao, "etapa": Etapa.VALOR}, PERGUNTA_VALOR)

    try:
        limite = banco.consultar_limite(sessao["cpf"])
    except DadosIndisponiveis:
        return responder_por_regra(
            Fase.CREDITO, sessao, f"{ERRO_BASE} Tente consultar seu limite novamente em instantes.",
        )
    return avancar(
        Fase.CREDITO, sessao, f"Seu limite vigente é {reais(limite)}. Posso ajudar com algo mais?",
        fatos=(f"Limite vigente da própria conta, consultado com autorização: {reais(limite)}.",),
    )


def responder_entrevista(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    sessao = estado["contexto"].copy()
    if not sessao.get("cpf"):
        return orientar_privacidade(estado)
    mensagem = estado["mensagem"].strip()
    etapa = sessao.get("etapa", Etapa.RENDA)
    if estado.get("acao") == "iniciar_entrevista":
        return avancar(Fase.ENTREVISTA, {**sessao, "etapa": Etapa.RENDA}, PERGUNTAS_ENTREVISTA[Etapa.RENDA])

    try:
        if etapa == Etapa.RENDA:
            sessao["renda"] = valor_na_etapa(mensagem, "renda")
            proxima = Etapa.EMPREGO
        elif etapa == Etapa.EMPREGO:
            sessao["emprego"] = emprego_na_entrevista(mensagem)
            proxima = Etapa.DESPESAS
        elif etapa == Etapa.DESPESAS:
            sessao["despesas"] = valor_na_etapa(mensagem, "despesas")
            proxima = Etapa.DEPENDENTES
        elif etapa == Etapa.DEPENDENTES:
            sessao["dependentes"] = dependentes_na_entrevista(mensagem)
            proxima = Etapa.DIVIDAS
        else:
            tem_dividas = resposta_sobre_dividas(mensagem)
            if tem_dividas is None:
                raise ValueError("Resposta inválida")
            score = calcular_score(sessao["renda"], sessao["emprego"], sessao["despesas"], sessao["dependentes"], tem_dividas)
            runtime.context.banco.atualizar_score(sessao["cpf"], score)
            limite = sessao["limite_pendente"]
            return avancar(
                Fase.CREDITO, {
                    "cpf": sessao["cpf"], "etapa": Etapa.REANALISE,
                    "limite_pendente": limite, "score_pendente": score,
                },
                f"Entrevista concluída. Seu score foi atualizado para {score}. Quer reanalisar o pedido de {reais(limite)} com o novo score? Responda sim ou não.",
                fatos=(f"Entrevista concluída. Score atualizado para {score}. Pedido de {reais(limite)} aguarda confirmação para reanálise.",),
            )
    except ValueError:
        return avancar(
            Fase.ENTREVISTA, sessao, f"Não consegui interpretar essa resposta. {PERGUNTAS_ENTREVISTA[etapa]}",
            fatos=(f"A entrada não foi aceita. {TAREFAS_DA_ETAPA[etapa]}",),
        )
    except DadosIndisponiveis:
        return responder_por_regra(
            Fase.ENTREVISTA, sessao, f"{ERRO_BASE} Pode reenviar a última resposta em instantes?",
        )

    sessao["etapa"] = proxima
    return avancar(Fase.ENTREVISTA, sessao, PERGUNTAS_ENTREVISTA[proxima])

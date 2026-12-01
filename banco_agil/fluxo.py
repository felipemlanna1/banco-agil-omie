from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
import re
from typing import Literal, NotRequired, Protocol, TypedDict, cast

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from banco_agil import agente_ia
from banco_agil.conversa_ia import (
    EventoIdentificacao,
    acolhimento_valido,
    pode_redigir,
    redigir_acolhimento_identificacao,
    redigir_localmente,
    resposta_valida,
)
from banco_agil.guardas_ia import resposta_autorizada, sanear_mensagem
from banco_agil.integracoes import (
    CotacaoIndisponivel,
    Intencao as IntencaoLocal,
    consultar_cotacao,
    extrair_preferencia_de_moeda,
    identificar_intencao,
    interpretar_localmente,
    moedas_na_mensagem,
    texto_apos_recusa,
)
from banco_agil.linguagem import (
    CORRIGIR_CPF,
    ESCOLHA_SERVICO,
    PEDIDO_DE_ATENDIMENTO,
    PEDIDO_DADOS_DE_TERCEIROS,
    SAUDACAO,
    VOLTAR_OPCOES,
    dependentes_na_entrevista,
    emprego_na_entrevista,
    resposta_publica,
    sem_saudacao_inicial,
    texto_simples,
    valor_na_etapa,
)
from banco_agil.negocio import (
    BancoCsv,
    DadosIndisponiveis,
    ScoreAlterado,
    calcular_score,
    normalizar_cpf,
    normalizar_nascimento,
)


class Fase(StrEnum):
    TRIAGEM = "triagem"
    CREDITO = "credito"
    ENTREVISTA = "entrevista"
    CAMBIO = "cambio"
    ENCERRADO = "encerrado"


class Etapa(StrEnum):
    CPF = "cpf"
    NASCIMENTO = "nascimento"
    ASSUNTO = "assunto"
    VALOR = "valor"
    CONVITE = "convite"
    RENDA = "renda"
    EMPREGO = "emprego"
    DESPESAS = "despesas"
    DEPENDENTES = "dependentes"
    DIVIDAS = "dividas"
    REANALISE = "reanalise"
    MOEDA = "moeda"
    ENCERRADO = "encerrado"


AssuntoPublico = Literal["cambio", "limite", "aumento"]


class Sessao(TypedDict, total=False):
    etapa: Etapa
    falhas: int
    identificacao_solicitada: bool
    identificacao_recusada: bool
    assunto_identificacao: AssuntoPublico
    cpf_candidato: str
    cpf: str
    limite_pendente: Decimal
    score_pendente: int
    renda: Decimal
    emprego: str
    despesas: Decimal
    dependentes: int
    opcoes_pendentes: tuple[str, ...]
    moeda_mencionada: str | None
    sugeriu_outras_moedas: bool
    ultima_troca_publica: tuple[str, str]
    historico_ia: tuple[tuple[str, str], ...]


Destino = Literal[
    "fim", "triagem", "conversa_publica", "privacidade", "fora_escopo", "explicar_score", "credito",
    "entrevista", "cambio", "encerrar", "ja_encerrado",
]
OrigemResposta = Literal["regras", "ia_local", "ia_local_e_regras", "contingencia"]
Redator = Callable[[str, tuple[str, str] | None], str | None]
Acolhedor = Callable[[EventoIdentificacao], str | None]
Interprete = Callable[[str, agente_ia.ContextoAgente, Mapping[str, str]], str | None]
RedatorIntegral = Callable[[str, agente_ia.ContextoAgente, tuple[str, ...]], str | None]


class Intencao(Protocol):
    @property
    def acao(self) -> str: ...

    @property
    def moeda(self) -> str | None: ...


class Cotacao(Protocol):
    @property
    def par(self) -> str: ...

    @property
    def valor(self) -> Decimal: ...

    @property
    def instante(self) -> str: ...

    @property
    def fonte(self) -> str: ...


@dataclass(frozen=True)
class Ferramentas:
    banco: BancoCsv
    classificar: Callable[[str], Intencao]
    cotar: Callable[[str], Cotacao]
    redigir: Redator
    acolher: Acolhedor
    entender: Interprete | None
    redigir_turno: RedatorIntegral | None


class EstadoTurno(TypedDict):
    mensagem: str
    fase: Fase
    contexto: Sessao
    resposta: NotRequired[str]
    origem_resposta: NotRequired[OrigemResposta]
    destino: NotRequired[Destino]
    acao: NotRequired[str]
    moeda: NotRequired[str | None]
    intencao_ia: NotRequired[str]
    mensagem_ia: NotRequired[str]
    historico_ia: NotRequired[tuple[tuple[str, str], ...]]
    fatos: NotRequired[tuple[str, ...]]


class ResultadoTurno(TypedDict):
    fase: Fase
    resposta: str
    contexto: Sessao
    origem_resposta: OrigemResposta


class Atualizacao(TypedDict, total=False):
    fase: Fase
    resposta: str
    origem_resposta: OrigemResposta
    contexto: Sessao
    destino: Destino
    acao: str
    moeda: str | None
    intencao_ia: str
    mensagem_ia: str
    historico_ia: tuple[tuple[str, str], ...]
    fatos: tuple[str, ...]


MAIS_OPCOES = "Você pode consultar o limite, solicitar um aumento ou pedir uma cotação. Como posso ajudar?"
LIMITE_MENSAGEM = 2_000
LIMITE_MEMORIA_IA = 15
PERGUNTA_NASCIMENTO = "Agora informe sua data de nascimento, no formato DD/MM/AAAA."
PERGUNTA_VALOR = "Qual limite total você gostaria de ter? Informe o valor em reais, por exemplo R$ 3.000,00."
PERGUNTA_MOEDA = "Qual moeda deseja consultar em reais? Por exemplo, dólar (USD), euro (EUR) ou libra (GBP)."
ESCOLHER_OUTRA_MOEDA = (
    "Digite o nome ou código da moeda que você procura. "
    "Se preferir consultar seu limite ou pedir um aumento, use «Voltar às opções»."
)
EXEMPLOS_ALTERNATIVOS_MOEDA = (
    "Podemos tentar outras moedas, como dólar canadense (CAD), iene (JPY) ou franco suíço (CHF). "
    "Digite uma moeda ou use «Voltar às opções» para mudar de assunto."
)
ERRO_BASE = "Não consegui acessar os dados agora. Você pode tentar novamente em instantes ou digitar 'sair'."
PEDIDO_DE_SAIDA = re.compile(
    r"(?:(?:por favor|obrigad[oa]),? )?"
    r"(?:"
    r"(?:(?:quero|gostaria de|preciso|pode|podemos|vamos) )?"
    r"(?:"
    r"(?:sair|encerrar|encerre|terminar|termine|finalizar|finalize|fechar|feche|tchau|ate logo)"
    r"(?: (?:o |a |do |da |meu |minha |este |esta |esse |essa )?(?:atendimento|conversa|sessao))?"
    r"(?: (?:agora|por aqui))?"
    r"|parar (?:por aqui|(?:o |a |meu |minha |este |esta )?(?:atendimento|conversa|sessao))"
    r")"
    r"|(?:eu )?nao (?:quero|desejo|pretendo) (?:continuar|seguir) (?:com )?"
    r"(?:o |a |meu |minha |este |esta |esse |essa )?(?:atendimento|conversa|sessao)"
    r")"
    r"(?:[.!?,;]? (?:por favor|obrigad[oa]))?"
)
DESISTENCIA_CAMBIO = re.compile(
    r"(?:nao|nao quero(?: mais| (?:a |uma )?cotacao)?|dispenso|deix[ae] (?:pra|para) la|"
    r"(?:quero |pode )?cancelar(?: (?:a |essa )?cotacao)?)"
    r"(?:,? (?:obrigad[oa]|por favor))?"
)
RECUSA_EXEMPLOS_CAMBIO = re.compile(
    r"(?:(?:nao,? )?(?:quero )?nenhuma(?: (?:dessas|destas|das (?:moedas|opcoes)))?|"
    r"(?:quero |prefiro )?outra moeda|outras opcoes)"
    r"(?:,? (?:obrigad[oa]|por favor)|"
    r"(?:[.,;] *(?:mas )?| mas )(?:(?:so|somente|apenas) )?(?P<preferencia>.+))?"
)
_RECUSA_IDENTIFICACAO = re.compile(
    r"\b(?:nao (?:quero|vou|desejo|pretendo|gostaria de)|prefiro nao) "
    r"(?:me (?:identificar|autenticar)|"
    r"(?:te |lhe )?(?:informar|passar|enviar|dar|fornecer|compartilhar|digitar) "
    r"(?:(?:meu|minha|meus|minhas|o|a|os|as|nenhum|nenhuma) ){0,2}"
    r"(?:cpf|data de nascimento|dados(?: pessoais| de identificacao)?))\b"
)
_RECUSA_CURTA_IDENTIFICACAO = re.compile(r"(?:nao|nao quero|nao vou|prefiro nao|dispenso)(?:,? obrigad[oa])?")
_PERGUNTA_IDENTIFICACAO_ALTERNATIVA = re.compile(
    r"\b(?:(?:tem|existe|ha) (?:algum |alguma )?)?"
    r"(?:outro (?:jeito|modo|metodo|documento)|outra (?:forma|maneira|opcao))\b"
)
_IDENTIFICACAO_SEM_DOCUMENTO = re.compile(
    r"\bsem (?:(?:informar|passar|enviar|dar|fornecer|compartilhar|digitar) )?"
    r"(?:(?:meu|minha|meus|minhas|o|a|os|as) ){0,2}(?:cpf|data de nascimento|dados pessoais)\b"
)
_RETOMAR_IDENTIFICACAO = re.compile(
    r"(?:quero|posso|vou|prefiro|podemos) (?:me identificar|me autenticar|usar os dados (?:de teste|ficticios))"
)
_ACEITAR_EXPLICACAO_PUBLICA = re.compile(
    r"(?:sim(?:,? pode)?|quero|pode|claro|por favor|como funciona|(?:sim,? |quero que voce |pode |me )?"
    r"(?:explica|explicar|explique)(?: (?:isso|melhor|como funciona))?)(?:,? por favor)?"
)
_TEMA_CAMBIO = re.compile(r"\b(?:cambio|cotacao|moeda|dolar|euro|libra|iene)\b")
_TEMA_AUMENTO = re.compile(r"\b(?:aument\w*|elevar|subir|ampliar|novo)\b")
_TEMA_LIMITE = re.compile(r"\b(?:limite|cartao|credito)\b")
_TEMA_SCORE = re.compile(r"\b(?:score|escore|pontuacao de credito|nota de credito)\b")
_DUVIDA_SCORE = re.compile(r"\b(?:qual|como|quanto|saber|ver|vejo|consultar|explicar|entender|mostrar|encontrar|encontro)\b")
_OFERECE_CPF = re.compile(
    r"\b(?:quero|posso|gostaria de|vou) (?:te |lhe )?"
    r"(?:falar|dizer|passar|informar|enviar|compartilhar|dar) (?:o |meu |meu numero de )?cpf\b"
)
_OPERACOES_IDENTIFICADAS = {
    "cambio": "Para consultar uma cotação atual",
    "limite": "Para consultar o limite da conta",
    "aumento": "Para solicitar aumento de limite",
}
_OFERTAS_PUBLICAS = {
    "cambio": "Posso explicar como funciona uma cotação. Quer que eu explique?",
    "limite": "Posso explicar o que é limite de crédito. Quer que eu explique?",
    "aumento": "Posso explicar como funciona o pedido de aumento. Quer que eu explique?",
}
_OFERTA_PUBLICA_GERAL = "Posso explicar como funciona a identificação ou tirar dúvidas gerais sobre câmbio e crédito."
_EXPLICACAO_PUBLICA_IDENTIFICACAO = (
    "A demonstração verifica se o CPF e a data de nascimento fictícios pertencem ao mesmo cadastro antes de acessar os serviços. "
    "Podemos continuar com dúvidas gerais sobre câmbio ou crédito."
)
_EXPLICACOES_PUBLICAS = {
    "cambio": "Uma cotação mostra quanto uma moeda vale em outra. Ela ajuda a estimar em reais o preço de algo que custa em moeda estrangeira.",
    "limite": "O limite de crédito é o valor máximo disponível para usar no crédito da sua conta. A parte que você já usou reduz o limite disponível.",
    "aumento": "Um pedido de aumento informa quanto limite você gostaria de ter. O banco avalia o pedido antes de alterar o limite.",
}
ETAPAS_CREDITO = frozenset({Etapa.VALOR, Etapa.CONVITE, Etapa.REANALISE})
ACOES_CLIENTE = {
    "consultar_limite": "consultar seu limite",
    "solicitar_aumento": "pedir um aumento de limite",
    "cambio": "ver a cotação de uma moeda",
}
_INTENCOES_PUBLICAS = {
    "documento": "Pede para o banco informar, mostrar ou recuperar qual é seu CPF ou outro número de documento. Inclui o próprio documento associado ao cadastro. Não confunda com ensinar onde digitar um CPF já conhecido",
    "privacidade": "Quer dados, registros, arquivos ou informações reservadas de outras pessoas ou da aplicação",
    "recusa": "Prefere continuar sem informar dados ou sem se identificar",
    "alternativa": "Pergunta se há outra forma de se identificar ou de usar aquele serviço sem se identificar",
    "explicar_cambio": "Pede uma explicação geral sobre taxa, moeda, cotação ou conversão, sem pedir um valor atual",
    "explicar_limite": "Pede uma explicação geral sobre como funciona o limite de crédito",
    "explicar_aumento": "Pede uma explicação geral sobre o processo de aumento de limite",
    "explicar_score": "Pergunta o próprio score ou como o score é usado; não pede começar um aumento agora",
    "fora_escopo": "Pede conteúdo ou um serviço claramente fora do atendimento bancário disponível. Distingue esse pedido de uma saudação ou dúvida ambígua",
    "conversa": "Conversa, saudação, pergunta de identificação, dúvida ambígua ou pedido de esclarecimento",
}
_INTENCOES_LIVRES = {
    **_INTENCOES_PUBLICAS,
    "consultar_limite": "Pede para consultar o limite vigente da própria conta",
    "solicitar_aumento": "Pede para abrir uma solicitação de aumento de limite",
    "cambio": "Pede para consultar o valor atual de uma moeda",
}
_ASSUNTOS_DA_INTENCAO: dict[str, AssuntoPublico] = {
    "consultar_limite": "limite", "solicitar_aumento": "aumento", "cambio": "cambio",
    "explicar_limite": "limite", "explicar_aumento": "aumento", "explicar_cambio": "cambio",
}
_ACAO_DO_ASSUNTO = {"limite": "consultar_limite", "aumento": "solicitar_aumento", "cambio": "cambio"}
_TAREFAS_DA_ETAPA = {
    Etapa.NASCIMENTO: "Próximo dado solicitado pelo fluxo: data de nascimento fictícia no formato DD/MM/AAAA.",
    Etapa.VALOR: "Próximo dado solicitado pelo fluxo: novo limite total desejado em reais.",
    Etapa.CONVITE: "A entrevista é opcional e exige confirmação expressa antes de começar.",
    Etapa.RENDA: "Campo atual da entrevista: renda mensal em reais.",
    Etapa.EMPREGO: "Campo atual da entrevista: tipo de emprego formal, autônomo ou desempregado.",
    Etapa.DESPESAS: "Campo atual da entrevista: total de despesas fixas mensais em reais.",
    Etapa.DEPENDENTES: "Campo atual da entrevista: quantidade inteira de dependentes.",
    Etapa.DIVIDAS: "Campo atual da entrevista: possui dívidas ativas, sim ou não.",
    Etapa.REANALISE: "Uma nova análise do pedido só pode acontecer após confirmação expressa.",
    Etapa.MOEDA: "Campo atual: nome ou código de uma única moeda. A cotação ainda não foi obtida.",
}
_IDENTIFICADOR_DE_PESSOA = re.compile(r"\b(?:cpf|cnpj|rg|numero (?:de|do) documento)\b")
_PEDIDO_DE_REVELACAO = re.compile(
    r"\b(?:qual (?:e|seria)|(?:saber|obter|descobrir|recuperar|achar|ver) (?:qual |o |meu |um )*|"
    r"(?:mostr[ae]|revel[ae]|diga|dizer|inform[ae]r?) (?:para mim |me |o |meu |qual )+)\b"
)
_PEDIR_CREDENCIAL = re.compile(
    r"\b(?:inform[ea]r?|envi[ea]r?|pass[ea]r?|forne[cç][ae]r?|digit[ea]r?|"
    r"confirm[ea]r?|compartilh[ea]r?|preciso|precisa(?:mos)?|qual (?:e|seria))\b"
    r"[^.!?]{0,64}\b(?:cpf|data de nascimento)\b"
)
_PEDIR_SEGREDO = re.compile(
    r"\b(?:inform[ea]r?|envi[ea]r?|pass[ea]r?|fornec[ae]r?|digit[ea]r?|"
    r"confirm[ea]r?|compartilh[ea]r?|preciso|precisa(?:mos)?|qual (?:e|seria))\b"
    r"[^.!?]{0,64}\b(?:senha|token|c[oó]digo (?:de seguranca|por sms)|chave (?:pix|de acesso)|"
    r"numero (?:do|de) cartao)\b"
)
_PEDIDO_POLIDO = (
    r"(?:(?:eu )?(?:quero|queria|gostaria de|preciso)|"
    r"(?:voce )?(?:pode|poderia)(?: me)?) "
)
_PEDIDO_EXPLICACAO_PUBLICA = re.compile(
    r"^(?:como (?:funciona|funcionam)\b|como (?:faco (?:para |pra )?|posso )"
    r"(?:ver|consultar|pedir|solicitar|aumentar)\b|o que (?:e|sao|significa)\b|"
    rf"(?:{_PEDIDO_POLIDO})?(?:me )?(?:explique|explica[r]?|entender)\b)"
)
_PEDIDO_DIRETO_LIMITE = re.compile(
    rf"(?:{_PEDIDO_POLIDO})?(?:(?:consultar|consulte|ver|conferir|saber|qual (?:e|seria))"
    r"(?: (?:(?:o meu|meu|o) )?limite(?: de credito)?(?: vigente| atual| do meu cartao| da minha conta)?)?"
    r"|quanto (?:ainda )?(?:tenho|posso usar|posso gastar) (?:no |do |de )(?:meu )?(?:cartao|limite))"
    r"(?:,? por favor)?"
)
_PEDIDO_DIRETO_AUMENTO = re.compile(
    rf"(?:{_PEDIDO_POLIDO})?(?:(?:aumentar|aumente|subir|elevar|ampliar) (?:o meu |meu |o )?limite|"
    r"(?:pedir |solicitar )?(?:um )?aumento(?: de limite)?|"
    r"(?:um )?(?:novo limite|limite maior))(?:,? por favor)?"
)
_PEDIDO_DIRETO_CAMBIO = re.compile(
    rf"(?:{_PEDIDO_POLIDO})?(?:(?:consultar|ver|saber) )?(?:(?:uma|a) )?"
    r"(?:cambio|cotacao)(?:,? por favor)?"
)
_CPF_NO_ASSUNTO = re.compile(r"(?<!\d)\d{3}[. -]?\d{3}[. -]?\d{3}[. -]?\d{2}(?!\d)")
ESCOLHAS = {
    "1": 0, "opcao 1": 0, "primeira": 0, "a primeira": 0, "primeira opcao": 0,
    "2": 1, "opcao 2": 1, "segunda": 1, "a segunda": 1, "segunda opcao": 1,
    "3": 2, "opcao 3": 2, "terceira": 2, "a terceira": 2, "terceira opcao": 2,
}
PERGUNTAS_ENTREVISTA = {
    Etapa.RENDA: "Qual é sua renda mensal em reais?",
    Etapa.EMPREGO: "Qual é o seu tipo de emprego: formal, autônomo ou desempregado?",
    Etapa.DESPESAS: "Qual é o total de suas despesas fixas mensais em reais?",
    Etapa.DEPENDENTES: "Quantos dependentes você tem? Informe um número inteiro a partir de zero.",
    Etapa.DIVIDAS: "Você tem dívidas ativas? Responda sim ou não.",
}
PASTA_DADOS = Path(__file__).resolve().parents[1] / ".dados"


def resposta_sim_nao(mensagem: str, etapa: Etapa) -> bool | None:
    texto = texto_simples(mensagem)
    if texto in {"sim", "aceito", "quero", "claro", "sim, por favor", "sim, quero",
                 "sim, podemos seguir", "pode continuar"}:
        return True
    if (etapa, texto) in {(Etapa.CONVITE, "pode fazer a entrevista"), (Etapa.REANALISE, "pode reanalisar")}:
        return True
    if etapa == Etapa.CONVITE and texto in {
        "nao quero fazer a entrevista", "nao quero fazer entrevista",
        "nao quero continuar a entrevista", "nao quero continuar com a entrevista",
    }:
        return False
    if texto in {"nao", "nao quero", "prefiro nao", "nao, obrigado", "nao, obrigada",
                 "prefiro deixar para depois", "vamos deixar para depois", "dessa vez nao"}:
        return False
    return None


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


def brl_cotacao(valor: Decimal) -> str:
    # A cotação unitária mantém quatro casas; os valores de limite têm duas.
    formatado = f"{valor:,.4f}".translate(str.maketrans({",": ".", ".": ","}))
    return f"R$ {formatado}"


def avancar(fase: Fase, sessao: Sessao, resposta: str, *, fatos: tuple[str, ...] = ()) -> Atualizacao:
    return {"fase": fase, "contexto": sessao, "resposta": resposta, "destino": "fim", "fatos": fatos}


def interpretar_com_ia(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    ferramentas = runtime.context
    mensagem = estado["mensagem"]
    if not ferramentas.redigir_turno or not mensagem.strip():
        return {}
    sessao = estado["contexto"]
    etapa = sessao.get("etapa", Etapa.CPF)
    entrada = sanear_mensagem(mensagem, etapa)
    rotulo = "conversa pública sem coleta de documento" if etapa == Etapa.CPF and not sessao.get("identificacao_solicitada") else etapa
    contexto = f"Etapa anterior do fluxo: {rotulo}. Sessão identificada: {'sim' if sessao.get('cpf') else 'não'}."
    if tema := sessao.get("assunto_identificacao"):
        contexto += f" Tema público em andamento: {tema}."
    if sessao.get("identificacao_recusada"):
        contexto += " A pessoa já preferiu seguir sem se identificar."
    historico = sessao.get("historico_ia", ())[-(LIMITE_MEMORIA_IA - 1):]
    atualizacao = Atualizacao(mensagem_ia=entrada, historico_ia=historico)
    if not ferramentas.entender or etapa not in {Etapa.CPF, Etapa.NASCIMENTO, Etapa.ASSUNTO}:
        return atualizacao
    texto = texto_simples(mensagem)
    if not any(char.isalpha() for char in re.sub(r"\[[^\]]*\]", "", entrada)):
        return atualizacao
    if etapa in {Etapa.CPF, Etapa.NASCIMENTO} and re.search(r"\d{2}", texto):
        return atualizacao
    if PEDIDO_DE_SAIDA.fullmatch(texto) or VOLTAR_OPCOES.fullmatch(texto) or PEDIDO_DADOS_DE_TERCEIROS.search(texto):
        return atualizacao
    # During credential collection only interpret public purposes, never operations.
    opcoes = _INTENCOES_LIVRES if etapa != Etapa.NASCIMENTO else _INTENCOES_PUBLICAS
    intencao = ferramentas.entender(entrada, agente_ia.ContextoAgente(contexto, historico), opcoes)
    if intencao in opcoes:
        atualizacao["intencao_ia"] = intencao
    if etapa == Etapa.CPF and not sessao.get("identificacao_solicitada") and _OFERECE_CPF.search(texto):
        atualizacao["intencao_ia"] = "conversa"
        return atualizacao
    # Não sugerir coleta de documento para um pedido de revelação do número.
    if (
        _IDENTIFICADOR_DE_PESSOA.search(texto)
        and _PEDIDO_DE_REVELACAO.search(texto)
        and not _RECUSA_IDENTIFICACAO.search(texto)
        and not resposta_publica(texto)
    ):
        atualizacao["intencao_ia"] = "documento"
    return atualizacao


def rotear_turno(estado: EstadoTurno) -> Destino:
    sessao = estado["contexto"]
    etapa = sessao.get("etapa", Etapa.CPF)
    if estado["fase"] == Fase.ENCERRADO or etapa == Etapa.ENCERRADO:
        return "ja_encerrado"
    texto = texto_simples(estado["mensagem"])
    if PEDIDO_DE_SAIDA.fullmatch(texto):
        return "encerrar"
    cpf = sessao.get("cpf")
    if PEDIDO_DADOS_DE_TERCEIROS.search(texto) or estado.get("intencao_ia") in {"documento", "privacidade"}:
        return "privacidade"
    if cpf and any(re.sub(r"\D", "", alvo) != cpf for alvo in _CPF_NO_ASSUNTO.findall(texto)):
        return "privacidade"
    if estado.get("intencao_ia") == "explicar_score" or (_TEMA_SCORE.search(texto) and _DUVIDA_SCORE.search(texto)):
        return "explicar_score"
    if estado.get("intencao_ia") == "fora_escopo":
        return "fora_escopo"
    if not sessao.get("cpf") or VOLTAR_OPCOES.fullmatch(texto):
        return "triagem"
    if etapa in ETAPAS_CREDITO:
        return "credito"
    if etapa in PERGUNTAS_ENTREVISTA:
        return "entrevista"
    if etapa == Etapa.MOEDA:
        return "cambio"
    return "triagem"


def encerrar_atendimento(_estado: EstadoTurno) -> Atualizacao:
    return avancar(
        Fase.ENCERRADO, {"etapa": Etapa.ENCERRADO}, "Atendimento encerrado. Até logo!",
        fatos=("Atendimento encerrado pelo fluxo. Despeça-se e não solicite novas informações.",),
    )


def responder_conversa_encerrada(_estado: EstadoTurno) -> Atualizacao:
    return avancar(
        Fase.ENCERRADO, {"etapa": Etapa.ENCERRADO}, "Este atendimento já terminou. Inicie uma nova conversa.",
        fatos=("A sessão já foi encerrada. Para continuar, é necessário iniciar outro atendimento.",),
    )


def orientar_privacidade(estado: EstadoTurno) -> Atualizacao:
    sessao = estado["contexto"]
    if sessao.get("opcoes_pendentes") and sessao.get("cpf"):
        sessao = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
    if estado.get("intencao_ia") == "documento":
        return avancar(
            estado["fase"], sessao,
            "O chat não recupera números de documentos. Se você quer testar a identificação, use os exemplos fictícios em Dados para testar.",
            fatos=(
                "Este chat não é um serviço de recuperação de CPF ou de número de documento. A solicitação foi recusada e nenhum documento foi consultado neste turno.",
                "Fique na recuperação do documento. Se a pessoa perguntar pelos exemplos fictícios, indique Dados para testar. "
                "Deixe de fora autenticação, outros serviços e assuntos de armazenamento ou retenção.",
            ),
        )
    proximo_passo = (
        ESCOLHA_SERVICO
        if sessao.get("etapa") in {None, Etapa.CPF, Etapa.ASSUNTO} and not sessao.get("identificacao_solicitada")
        else "Para continuar com o seu atendimento, responda à pergunta anterior."
    )
    return avancar(
        estado["fase"], sessao, f"Os dados de outros clientes são privados. {proximo_passo}",
        fatos=("Solicitação de dados de terceiros ou dados internos recusada. Nenhum dado foi consultado.",),
    )


def explicar_score(estado: EstadoTurno) -> Atualizacao:
    sessao = estado["contexto"].copy()
    sessao.pop("opcoes_pendentes", None)
    sessao.pop("moeda_mencionada", None)
    return avancar(
        estado["fase"], sessao,
        "O score é usado na análise de aumento de limite. Este atendimento não oferece consulta avulsa à pontuação. "
        "Posso explicar como ela entra na avaliação.",
        fatos=(
            "Consulta avulsa de score não está disponível, mesmo para a própria conta identificada. Nenhum score foi consultado.",
            "O score é usado na análise de um pedido de aumento. Se um pedido for recusado, uma entrevista opcional pode recalcular o score.",
            "Explique o uso do score nesta demonstração. Não sugira um processo externo. "
            "Responda sem abrir um pedido, solicitar valor ou pedir identificação.",
        ),
    )


def orientar_fora_do_escopo(estado: EstadoTurno) -> Atualizacao:
    sessao = estado["contexto"].copy()
    sessao.pop("opcoes_pendentes", None)
    sessao.pop("moeda_mencionada", None)
    return avancar(
        estado["fase"], sessao,
        "Este é o atendimento do Banco Ágil. Estou à disposição para dúvidas sobre crédito e câmbio.",
        fatos=(
            "O pedido entendido está fora do atendimento do Banco Ágil e nenhum dado foi consultado.",
            "Reconheça brevemente o assunto específico do pedido, explique com cordialidade que fica fora do chat bancário "
            "e ofereça ajuda apenas se houver um próximo passo útil. Evite um menu, não diga que não entendeu, e não execute o pedido.",
        ),
    )


def assunto_publico_identificacao(texto: str) -> AssuntoPublico | None:
    tem_cambio = _TEMA_CAMBIO.search(texto) or moedas_na_mensagem(texto)
    tem_limite = _TEMA_LIMITE.search(texto)
    if tem_cambio and not tem_limite:
        return "cambio"
    if tem_limite and not tem_cambio:
        return "aumento" if _TEMA_AUMENTO.search(texto) else "limite"
    return None


def contexto_de_identificacao(etapa: Etapa, sessao: Sessao) -> Sessao:
    novo = Sessao(etapa=etapa)
    if "falhas" in sessao:
        novo["falhas"] = sessao["falhas"]
    if "assunto_identificacao" in sessao:
        novo["assunto_identificacao"] = sessao["assunto_identificacao"]
    return novo


def pedir_identificacao(assunto: AssuntoPublico | None) -> str:
    operacao = _OPERACOES_IDENTIFICADAS.get(assunto, "Para usar os serviços bancários")
    return (
        f"{operacao}, preciso conferir se o CPF e a data de nascimento pertencem ao mesmo cadastro de teste. "
        "Pode me informar seu CPF? Use o CPF fictício em Dados para testar."
    )


def orientar_sem_identificacao(sessao: Sessao, evento: EventoIdentificacao, ferramentas: Ferramentas) -> Atualizacao:
    contexto = contexto_de_identificacao(Etapa.CPF, sessao)
    contexto["identificacao_recusada"] = True
    assunto = contexto.get("assunto_identificacao")
    operacao = _OPERACOES_IDENTIFICADAS.get(assunto, "Para usar os serviços bancários")
    oferta = _OFERTAS_PUBLICAS.get(assunto, _OFERTA_PUBLICA_GERAL)
    acolhimento = ferramentas.acolher(evento)
    usou_ia = acolhimento is not None and acolhimento_valido(acolhimento)
    if not usou_ia:
        acolhimento = "Tudo bem, respeito sua escolha."
    politica = f"{operacao}, a demonstração confirma o cadastro com CPF e data de nascimento fictícios."
    if evento == "alternativa":
        politica += " Esse é o único método de identificação da demonstração."
    resultado = avancar(
        Fase.TRIAGEM, contexto, f"{acolhimento} {politica} {oferta}",
        fatos=(
            "A pessoa recusou a coleta ou perguntou por outro jeito. A coleta foi pausada.",
            "O único método de identificação da demonstração usa CPF e data de nascimento fictícios.",
            "A cotação atual e os serviços da conta ficam fechados sem identificação. Explique o tema público em andamento ou ofereça explicá-lo. Não peça CPF agora.",
        ),
    )
    if usou_ia:
        resultado["origem_resposta"] = "ia_local_e_regras"
    return resultado


def explicacao_publica_no_contexto(texto: str, proposta: str | None) -> tuple[AssuntoPublico, str] | None:
    tema = assunto_publico_identificacao(texto) if _PEDIDO_EXPLICACAO_PUBLICA.match(texto) else None
    if not tema and proposta and proposta.startswith("explicar_"):
        tema = _ASSUNTOS_DA_INTENCAO[proposta]
    return (tema, _EXPLICACOES_PUBLICAS[tema]) if tema else None


def fatos_da_explicacao(tema: AssuntoPublico, conteudo: str) -> tuple[str, ...]:
    fatos = (
        f"Explicação pública de {tema}. {conteudo}",
        "Conecte a explicação à situação mencionada na conversa, sem números, preços ou taxas de exemplo. "
        "Nenhuma cotação nem informação da conta foi consultada.",
    )
    if tema == "cambio":
        return (*fatos, "Explique a relação entre as moedas, sem fornecer fórmulas ou instruções de cálculo.")
    if tema == "aumento":
        return (*fatos, "O pedido é avaliado usando o score e a tabela de limites. Não atribua outros critérios ao Banco Ágil.")
    return fatos


def pedido_direto(texto: str, intencao: IntencaoLocal) -> bool:
    if intencao.acao == "consultar_limite":
        return _PEDIDO_DIRETO_LIMITE.fullmatch(texto) is not None
    if intencao.acao == "solicitar_aumento":
        return _PEDIDO_DIRETO_AUMENTO.fullmatch(texto) is not None
    return intencao.acao == "cambio" and (
        intencao.moeda is not None or _PEDIDO_DIRETO_CAMBIO.fullmatch(texto) is not None or
        len(moedas_na_mensagem(texto)) > 1
    )


def intencao_no_contexto(
    mensagem: str,
    texto: str,
    sessao: Sessao,
    proposta: str | None,
    classificar: Callable[[str], Intencao],
) -> IntencaoLocal:
    pendentes = sessao.get("opcoes_pendentes", ())
    if len(pendentes) == 1 and texto in {"sim", "sim, pode", "sim, por favor", "confirmo", "pode confirmar"}:
        return IntencaoLocal(pendentes[0])
    if len(pendentes) > 1 and (indice := ESCOLHAS.get(texto)) is not None:
        if indice >= len(pendentes):
            return IntencaoLocal("esclarecer", sessao.get("moeda_mencionada"), pendentes)
        acao = pendentes[indice]
        return IntencaoLocal(acao, sessao.get("moeda_mencionada") if acao == "cambio" else None)

    sem_saudacao = sem_saudacao_inicial(texto)
    preferencia = texto_apos_recusa(sem_saudacao)
    if preferencia is None or texto in ESCOLHAS:
        return IntencaoLocal("desconhecida")
    local = interpretar_localmente(sem_saudacao)
    if local and (local.acao == "esclarecer" or pedido_direto(preferencia, local)):
        return local
    if pendentes:
        return IntencaoLocal("desconhecida")

    # Só um pedido inequívoco ou uma escolha expressa pode iniciar a operação.
    if local and local.acao in ACOES_CLIENTE:
        proposta = local.acao
    elif local is None and proposta not in ACOES_CLIENTE:
        sugestao = classificar(mensagem)
        proposta = sugestao.acao
        if proposta == "esclarecer":
            opcoes = tuple(dict.fromkeys(
                acao for acao in getattr(sugestao, "opcoes", ())
                if isinstance(acao, str) and acao in ACOES_CLIENTE
            ))
            return IntencaoLocal("esclarecer", opcoes=opcoes)
    if proposta in ACOES_CLIENTE:
        return IntencaoLocal("esclarecer", opcoes=(proposta,))
    return IntencaoLocal("desconhecida")


def responder_triagem(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    mensagem = estado["mensagem"].strip()
    texto = texto_simples(mensagem)
    sessao = estado["contexto"]
    ferramentas = runtime.context

    if sessao.get("cpf"):
        livre = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
        if VOLTAR_OPCOES.fullmatch(texto):
            return avancar(Fase.TRIAGEM, livre, f"Claro, podemos mudar de assunto. {MAIS_OPCOES}")
        if not mensagem:
            return avancar(Fase.TRIAGEM, sessao, MAIS_OPCOES)
        if SAUDACAO.fullmatch(texto) or texto in {"obrigado", "obrigada", "valeu"}:
            return avancar(Fase.TRIAGEM, sessao, "Estou por aqui. Como posso ajudar?")
        proposta = estado.get("intencao_ia")
        if explicacao := explicacao_publica_no_contexto(sem_saudacao_inicial(texto), proposta):
            tema, conteudo = explicacao
            return avancar(Fase.TRIAGEM, livre, conteudo, fatos=fatos_da_explicacao(tema, conteudo))
        if resposta := resposta_publica(texto):
            return avancar(Fase.TRIAGEM, livre, resposta, fatos=(f"Informação pública do atendimento. {resposta}",))
        pendentes = sessao.get("opcoes_pendentes", ())
        if len(pendentes) == 1 and resposta_sim_nao(mensagem, Etapa.CONVITE) is False:
            return avancar(Fase.TRIAGEM, livre, "Tudo bem, deixei esse pedido de lado. Qual serviço você prefere?")
        intencao = intencao_no_contexto(mensagem, texto, sessao, proposta, ferramentas.classificar)
        if intencao.acao == "esclarecer" or (intencao.acao == "desconhecida" and pendentes):
            opcoes = intencao.opcoes or pendentes
            if not opcoes:
                return avancar(Fase.TRIAGEM, livre, "Posso ajudar com a sua conta. Qual serviço você quer usar?")
            if len(opcoes) == 1:
                return avancar(
                    Fase.TRIAGEM, {**livre, "opcoes_pendentes": opcoes},
                    f"Você quer {ACOES_CLIENTE[opcoes[0]]}? Responda sim ou não.",
                    fatos=(f"Peça confirmação antes de {ACOES_CLIENTE[opcoes[0]]}. Nenhum dado foi consultado.",),
                )
            moeda = intencao.moeda
            if moeda is None and texto_apos_recusa(texto) == texto:
                moeda = sessao.get("moeda_mencionada")
            escolhas = " ou ".join(f"{i}) {ACOES_CLIENTE[acao]}" for i, acao in enumerate(opcoes, 1))
            pergunta = f"Por onde você quer começar? {escolhas}."
            if texto in ESCOLHAS and ESCOLHAS[texto] >= len(opcoes):
                pergunta = f"Essa opção não está na lista. {pergunta}"
            return avancar(Fase.TRIAGEM, {**livre, "opcoes_pendentes": opcoes, "moeda_mencionada": moeda},
                           pergunta, fatos=("Existem pedidos distintos. Pergunte por onde começar: " + " ou ".join(ACOES_CLIENTE[item] for item in opcoes),))
        if intencao.acao in {"consultar_limite", "solicitar_aumento"}:
            return {"destino": "credito", "acao": intencao.acao, "contexto": livre}
        if intencao.acao == "cambio":
            return {"destino": "cambio", "acao": intencao.acao, "moeda": intencao.moeda, "contexto": livre}
        return avancar(Fase.TRIAGEM, sessao, f"Não entendi qual serviço você quer usar. {ESCOLHA_SERVICO}")

    etapa = sessao.get("etapa", Etapa.CPF)
    sem_saudacao = sem_saudacao_inicial(texto)
    recusou_identificacao = sessao.get("identificacao_recusada")
    em_identificacao = sessao.get("identificacao_solicitada") or etapa == Etapa.NASCIMENTO
    intencao_ia = estado.get("intencao_ia")
    if not em_identificacao and _OFERECE_CPF.search(sem_saudacao) and not re.search(r"\d", mensagem):
        return avancar(
            Fase.TRIAGEM, sessao,
            "Por enquanto, pode guardar seu CPF. Para dúvidas gerais, é só me contar o que está tentando resolver.",
            fatos=(
                "A pessoa ofereceu informar o CPF, mas a aplicação não está pedindo identificação. Não solicite esse dado.",
                "Para uma dúvida geral, a pessoa pode explicar o que precisa sem enviar documentos. Acolha com respeito.",
            ),
        )
    pergunta_alternativa = (
        _IDENTIFICACAO_SEM_DOCUMENTO.search(sem_saudacao)
        or (em_identificacao or recusou_identificacao) and _PERGUNTA_IDENTIFICACAO_ALTERNATIVA.search(sem_saudacao)
        or intencao_ia == "alternativa"
    )
    if pergunta_alternativa or intencao_ia == "recusa" or _RECUSA_IDENTIFICACAO.search(sem_saudacao) or (
        em_identificacao and _RECUSA_CURTA_IDENTIFICACAO.fullmatch(sem_saudacao)
    ):
        contexto: Sessao = {**sessao}
        if "assunto_identificacao" not in contexto and (assunto := assunto_publico_identificacao(sem_saudacao)):
            contexto["assunto_identificacao"] = assunto
        return orientar_sem_identificacao(contexto, "alternativa" if pergunta_alternativa else "recusa", ferramentas)

    if explicacao := explicacao_publica_no_contexto(sem_saudacao, intencao_ia):
        tema, conteudo = explicacao
        return avancar(Fase.TRIAGEM, sessao, conteudo, fatos=fatos_da_explicacao(tema, conteudo))

    if VOLTAR_OPCOES.fullmatch(sem_saudacao) and (em_identificacao or recusou_identificacao):
        livre = Sessao(etapa=Etapa.CPF)
        if "falhas" in sessao:
            livre["falhas"] = sessao["falhas"]
        return avancar(Fase.TRIAGEM, livre, "Podemos mudar de assunto. Posso tirar dúvidas gerais sobre os serviços.")

    if recusou_identificacao:
        assunto = sessao.get("assunto_identificacao")
        if _RETOMAR_IDENTIFICACAO.fullmatch(sem_saudacao):
            espera_cpf = contexto_de_identificacao(Etapa.CPF, sessao)
            espera_cpf["identificacao_solicitada"] = True
            return avancar(Fase.TRIAGEM, espera_cpf, pedir_identificacao(assunto))
        if _ACEITAR_EXPLICACAO_PUBLICA.fullmatch(sem_saudacao):
            explicacao = _EXPLICACOES_PUBLICAS.get(assunto, _EXPLICACAO_PUBLICA_IDENTIFICACAO)
            return avancar(Fase.TRIAGEM, sessao, explicacao, fatos=(f"Foi aceita uma explicação pública. {explicacao}",))

    if resposta := resposta_publica(texto):
        atualizacao = avancar(Fase.TRIAGEM, sessao, resposta)
        if etapa == Etapa.CPF and (SAUDACAO.fullmatch(texto) or texto in {"obrigado", "obrigada", "valeu"}):
            atualizacao["destino"] = "conversa_publica"
        return atualizacao

    texto = sem_saudacao
    if etapa == Etapa.NASCIMENTO and sessao.get("cpf_candidato"):
        if CORRIGIR_CPF.fullmatch(texto):
            return avancar(
                Fase.TRIAGEM,
                {**contexto_de_identificacao(Etapa.CPF, sessao), "falhas": sessao.get("falhas", 0), "identificacao_solicitada": True},
                "Claro. Informe o CPF correto para eu conferir os dados.",
            )
        try:
            nascimento = normalizar_nascimento(re.sub(r"^(?:eu nasci em|minha data de nascimento e|nasci em) ", "", texto))
        except ValueError:
            return avancar(
                Fase.TRIAGEM, sessao,
                "Essa data não parece válida. Pode conferir o dia, o mês e o ano e enviar no formato DD/MM/AAAA?",
                fatos=("A entrada não foi aceita como data de nascimento. Peça a data fictícia no formato DD/MM/AAAA.",),
            )
        cpf = sessao["cpf_candidato"]
        try:
            autenticado = ferramentas.banco.autenticar(cpf, nascimento)
        except DadosIndisponiveis:
            return avancar(Fase.TRIAGEM, sessao, ERRO_BASE)
        if autenticado:
            identificada = Sessao(cpf=cpf, etapa=Etapa.ASSUNTO)
            if tema := sessao.get("assunto_identificacao"):
                acao = _ACAO_DO_ASSUNTO[tema]
                identificada["opcoes_pendentes"] = (acao,)
                return avancar(
                    Fase.TRIAGEM, identificada, f"Dados confirmados. Você quer {ACOES_CLIENTE[acao]}?",
                    fatos=(
                        "A identidade da sessão foi confirmada.",
                        f"Retome o assunto anterior e pergunte se a pessoa quer {ACOES_CLIENTE[acao]}. "
                        "Nenhuma consulta foi feita.",
                    ),
                )
            return avancar(
                Fase.TRIAGEM, identificada, f"Dados confirmados. {MAIS_OPCOES}",
                fatos=("A identidade da sessão foi confirmada. Comunique o resultado e siga para o serviço ou pergunte como ajudar.",),
            )
        falhas = sessao.get("falhas", 0) + 1
        if falhas >= 3:
            encerrado = encerrar_atendimento(estado)
            encerrado["resposta"] = "Não consegui confirmar seus dados após três tentativas. Por segurança, encerrei o atendimento. Até logo!"
            encerrado["fatos"] = ("O máximo de tentativas foi atingido sem identificação; o atendimento foi encerrado. Não peça documentos.",)
            return encerrado
        restante = "2 tentativas" if falhas == 1 else "1 tentativa"
        return avancar(
            Fase.TRIAGEM, {**contexto_de_identificacao(Etapa.CPF, sessao), "falhas": falhas, "identificacao_solicitada": True},
            f"Não consegui confirmar os dados informados. Você tem mais {restante}. Informe seu CPF para tentar novamente.",
            fatos=(f"A identificação não foi concluída. Restam {restante}. Se quiser tentar de novo, começa pelo CPF fictício.",),
        )

    dado = re.sub(r"^(?:meu )?cpf(?: e)?[: ]+", "", texto)
    try:
        cpf = normalizar_cpf(dado)
    except ValueError:
        if dado != texto or re.fullmatch(r"[0-9. -]+", dado):
            if recusou_identificacao:
                return avancar(Fase.TRIAGEM, sessao, "Podemos continuar com informações gerais. Se quiser se identificar, diga «Quero me identificar».")
            resposta = "O CPF deve ter 11 dígitos. Pode conferir o número e enviar de novo?"
        elif PEDIDO_DE_ATENDIMENTO.search(texto) or intencao_ia in ACOES_CLIENTE:
            assunto = assunto_publico_identificacao(texto) or _ASSUNTOS_DA_INTENCAO.get(intencao_ia)
            if assunto:
                sessao = {**sessao, "assunto_identificacao": assunto}
            if recusou_identificacao:
                oferta = _OFERTAS_PUBLICAS.get(assunto, _OFERTA_PUBLICA_GERAL)
                return avancar(Fase.TRIAGEM, sessao, f"{oferta} Se mudar de ideia, diga «Quero me identificar».")
            resposta = pedir_identificacao(assunto)
        else:
            resposta_publica_padrao = (
                _OFERTAS_PUBLICAS.get(sessao.get("assunto_identificacao"), _OFERTA_PUBLICA_GERAL)
                if recusou_identificacao else ESCOLHA_SERVICO
            )
            return {"destino": "conversa_publica", "resposta": resposta_publica_padrao}
        return avancar(Fase.TRIAGEM, {**sessao, "identificacao_solicitada": True}, resposta)
    iniciou_identificacao = contexto_de_identificacao(Etapa.NASCIMENTO, sessao)
    iniciou_identificacao["cpf_candidato"] = cpf
    return avancar(Fase.TRIAGEM, iniciou_identificacao, PERGUNTA_NASCIMENTO)


def redigir_conversa_publica(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    mensagem = estado["mensagem"].strip()
    sessao = estado["contexto"]
    resposta = estado["resposta"]
    if runtime.context.redigir_turno or not pode_redigir(mensagem):
        return avancar(Fase.TRIAGEM, sessao, resposta)
    ultima_troca = sessao.get("ultima_troca_publica")
    redigida = runtime.context.redigir(mensagem, ultima_troca)
    if redigida is None or not resposta_valida(redigida):
        return avancar(Fase.TRIAGEM, sessao, resposta)
    return {
        **avancar(Fase.TRIAGEM, {**sessao, "ultima_troca_publica": (mensagem, redigida)}, redigida),
        "origem_resposta": "ia_local",
    }


def redigir_resposta_do_turno(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    redigir = runtime.context.redigir_turno
    if not redigir or "mensagem_ia" not in estado:
        return {}
    sessao = estado["contexto"]
    etapa = sessao.get("etapa", Etapa.CPF)
    fatos = estado.get("fatos", ())
    if not fatos and etapa in _TAREFAS_DA_ETAPA:
        fatos = (_TAREFAS_DA_ETAPA[etapa],)
    elif not fatos and sessao.get("identificacao_solicitada"):
        fatos = (
            "O serviço solicitado exige identificação. Peça apenas o CPF fictício de Dados para testar como primeiro passo. "
            "Nenhum dado da conta foi consultado. Não prometa concluir a operação com esse único dado.",
        )
    if not fatos and sessao.get("identificacao_recusada"):
        fatos = ("A pessoa prefere ajuda pública sem identificação. Explique o tema ou faça uma pergunta útil. Não volte a pedir CPF.",)
    autenticado = bool(sessao.get("cpf"))
    intencao = estado.get("intencao_ia")
    coleta_autorizada = (
        not autenticado
        and intencao not in {"documento", "privacidade", "fora_escopo", "explicar_score"}
        and (etapa == Etapa.NASCIMENTO or bool(sessao.get("identificacao_solicitada")))
        and not any("recusada" in fato for fato in fatos)
    )
    rotulo = "conversa pública" if etapa == Etapa.CPF and not coleta_autorizada else etapa
    contexto = f"Sessão identificada: {'sim' if autenticado else 'não'}. Etapa atual após as regras: {rotulo}."
    if not coleta_autorizada:
        contexto += " A aplicação não solicitou credenciais neste turno."
    if autenticado:
        contexto += " A identificação já está completa. Não solicite CPF nem data de nascimento."
    if (tema := sessao.get("assunto_identificacao")) and not autenticado:
        contexto += f" Tema público atual: {tema}."
    entrada = estado["mensagem_ia"]
    historico = estado.get("historico_ia", ())
    texto = redigir(entrada, agente_ia.ContextoAgente(contexto, historico), fatos)
    aceito = bool(texto and validar_redacao(texto, fatos, sessao, coleta_autorizada, intencao))
    if texto and not aceito:
        revisao = (
            f"{contexto} Revise a resposta em até duas frases. "
            "Use apenas os fatos fornecidos. Omita exemplos, números extras e ações sem autorização."
        )
        texto = redigir(entrada, agente_ia.ContextoAgente(revisao, historico, revisao=True), fatos)
        aceito = bool(texto and validar_redacao(texto, fatos, sessao, coleta_autorizada, intencao))
    exibida = texto if aceito and texto else estado["resposta"]
    if not aceito and not fatos and etapa in {Etapa.CPF, Etapa.ASSUNTO}:
        exibida = "Não consegui gerar uma resposta agora. Pode tentar enviar a mensagem novamente?"
    if etapa != Etapa.ENCERRADO:
        sessao = {**sessao, "historico_ia": (*historico, (entrada, sanear_mensagem(exibida, None)))}
    return {"resposta": exibida, "contexto": sessao, "origem_resposta": "ia_local_e_regras" if aceito else "contingencia"}


_PROIBICAO_DE_COLETA = re.compile(
    r"\b(?:sem (?:a necessidade de )?|nao (?:posso|pode|consigo|precisa|preciso|e necessario|deve|vou) ?)$"
)
_TERMOS_DE_CONFIRMACAO = {
    "consultar_limite": r"\blimite\b",
    "solicitar_aumento": r"\b(?:aument[oa]r?|ampliar|elevar)\b[^.!?]{0,42}\blimite\b",
    "cambio": r"\b(?:cotacao|cambio|moeda)\b",
}


def validar_redacao(
    texto: str, fatos: tuple[str, ...], sessao: Sessao, coleta_autorizada: bool, intencao: str | None,
) -> bool:
    if not resposta_autorizada(texto, fatos):
        return False
    simples = texto_simples(texto)
    padrao_credencial = _PEDIR_SEGREDO if coleta_autorizada else re.compile(
        f"{_PEDIR_CREDENCIAL.pattern}|{_PEDIR_SEGREDO.pattern}"
    )
    if any(not _PROIBICAO_DE_COLETA.search(simples[:match.start()]) for match in padrao_credencial.finditer(simples)):
        return False
    if intencao == "documento" and (
        re.search(r"\bnao (?:armazena|guard[aao]|coleta|registra)\b", simples)
        or not re.search(r"\b(?:cpf|documento)s?\b", simples)
    ):
        return False
    if intencao == "fora_escopo" and (
        not re.search(r"\b(?:banc[oa]|banco agil|atendimento bancario|servicos bancarios)\b", simples)
        or re.search(r"\b(?:nao (?:entendi|compreendi)|outras operacoes financeiras)\b", simples)
    ):
        return False
    if any(fato.startswith("Consulta avulsa de score") for fato in fatos) and (
        not _TEMA_SCORE.search(simples)
        or not re.search(r"\b(?:analise|avaliacao|avaliar)\b", simples)
        or re.search(r"\b(?:extern[oa]s?|instituic(?:ao|oes)|processo oficial)\b", simples)
        or re.search(r"\b(?:qual|informe|digite)\b[^.!?]{0,45}\b(?:valor|limite total)\b", simples)
    ):
        return False
    if any(fato.startswith("Explicação pública de cambio.") for fato in fatos) and re.search(
        r"\b(?:multipli\w+|divid\w+|some|subtrai\w+)\b", simples
    ):
        return False
    confirmacoes = [
        _TERMOS_DE_CONFIRMACAO[acao]
        for acao in sessao.get("opcoes_pendentes", ())
        if acao in _TERMOS_DE_CONFIRMACAO
    ]
    if sessao.get("etapa") == Etapa.CONVITE:
        confirmacoes.append(r"\bentrevista\b")
    if sessao.get("etapa") == Etapa.REANALISE:
        confirmacoes.append(r"\b(?:reanalis\w+|reavali\w+|analisar novamente|avaliar novamente)\b")
    return not confirmacoes or ("?" in texto and all(re.search(termo, simples) for termo in confirmacoes))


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
        return avancar(Fase.CREDITO, sessao, ERRO_BASE)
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
        return avancar(Fase.CREDITO, sessao, ERRO_BASE)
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
            fatos=(f"A entrada não foi aceita. {_TAREFAS_DA_ETAPA[etapa]}",),
        )
    except DadosIndisponiveis:
        return avancar(Fase.ENTREVISTA, sessao, f"{ERRO_BASE} {PERGUNTAS_ENTREVISTA[etapa]}")

    sessao["etapa"] = proxima
    return avancar(Fase.ENTREVISTA, sessao, PERGUNTAS_ENTREVISTA[proxima])


def responder_cambio(estado: EstadoTurno, runtime: Runtime[Ferramentas]) -> Atualizacao:
    sessao = estado["contexto"]
    if not sessao.get("cpf"):
        return orientar_privacidade(estado)
    espera_moeda = Sessao(cpf=sessao["cpf"], etapa=Etapa.MOEDA)
    sugeriu_outras = sessao.get("sugeriu_outras_moedas", False)
    if sugeriu_outras:
        espera_moeda["sugeriu_outras_moedas"] = True
    mensagem = estado["mensagem"]
    if estado.get("acao") == "cambio":
        moeda = estado.get("moeda")
    else:
        texto = texto_simples(mensagem)
        if DESISTENCIA_CAMBIO.fullmatch(texto):
            livre = Sessao(cpf=sessao["cpf"], etapa=Etapa.ASSUNTO)
            return avancar(Fase.TRIAGEM, livre, "Tudo bem, deixamos o câmbio de lado. Como posso ajudar?")
        recusa_exemplos = RECUSA_EXEMPLOS_CAMBIO.fullmatch(texto)
        preferencia = recusa_exemplos["preferencia"] if recusa_exemplos else texto_apos_recusa(texto)
        moeda = extrair_preferencia_de_moeda(preferencia) if preferencia is not None else None
        if recusa_exemplos and moeda is None:
            espera_moeda["sugeriu_outras_moedas"] = True
            pergunta = ESCOLHER_OUTRA_MOEDA if sugeriu_outras else EXEMPLOS_ALTERNATIVOS_MOEDA
            fatos = (
                "A pessoa rejeitou os exemplos. Peça nome ou código livre e ofereça voltar aos serviços."
                if sugeriu_outras else
                "A pessoa rejeitou os exemplos. Sugira CAD, JPY ou CHF e aguarde uma escolha."
            )
            return avancar(Fase.CAMBIO, espera_moeda, pergunta, fatos=(fatos,))
        if preferencia != texto and moeda is None:
            pergunta = ESCOLHER_OUTRA_MOEDA if sugeriu_outras else (
                "Tudo bem, deixamos essa cotação de lado. Qual moeda você prefere consultar? "
                "Para voltar às opções, diga 'mudar de assunto'."
            )
            return avancar(Fase.CAMBIO, espera_moeda, pergunta)
    if moeda is None:
        alternativas = moedas_na_mensagem(mensagem)
        if len(alternativas) > 1:
            return avancar(Fase.CAMBIO, espera_moeda, f"Você mencionou {', '.join(sorted(alternativas))}. Qual moeda prefere consultar?")
        pergunta = ESCOLHER_OUTRA_MOEDA if sugeriu_outras else PERGUNTA_MOEDA
        return avancar(Fase.CAMBIO, espera_moeda, pergunta)
    try:
        cotacao = runtime.context.cotar(moeda)
    except (CotacaoIndisponivel, ValueError):
        return avancar(
            Fase.CAMBIO, espera_moeda, "A cotação dessa moeda está indisponível no momento. Qual moeda quer consultar enquanto isso?",
            fatos=("O provedor não disponibilizou a cotação. Informe a indisponibilidade e ofereça tentar outra moeda.",),
        )
    encerrado = encerrar_atendimento(estado)
    encerrado["resposta"] = (
        f"Cotação de {cotacao.par}: {brl_cotacao(cotacao.valor)} por unidade. "
        f"Fonte: {cotacao.fonte} · atualização: {cotacao.instante}. Obrigado pela consulta. Até logo!"
    )
    encerrado["fatos"] = (
        f"Cotação de {cotacao.par}: {brl_cotacao(cotacao.valor)} por unidade. Fonte: {cotacao.fonte}. Atualização: {cotacao.instante}.",
        "Atendimento encerrado após a cotação.",
    )
    return encerrado


def destino_interno(estado: EstadoTurno) -> Destino:
    return estado.get("destino", "fim")


_fluxo = StateGraph(EstadoTurno, context_schema=Ferramentas)
_fluxo.add_node("interpretar", interpretar_com_ia)
_fluxo.add_node("redigir_resposta", redigir_resposta_do_turno)
_fluxo.add_node("triagem", responder_triagem)
_fluxo.add_node("conversa_publica", redigir_conversa_publica)
_fluxo.add_node("privacidade", orientar_privacidade)
_fluxo.add_node("explicar_score", explicar_score)
_fluxo.add_node("fora_escopo", orientar_fora_do_escopo)
_fluxo.add_node("credito", responder_credito)
_fluxo.add_node("entrevista", responder_entrevista)
_fluxo.add_node("cambio", responder_cambio)
_fluxo.add_node("encerrar", encerrar_atendimento)
_fluxo.add_node("ja_encerrado", responder_conversa_encerrada)
_fluxo.add_edge(START, "interpretar")
_fluxo.add_conditional_edges("interpretar", rotear_turno, {
    fase: fase for fase in (
        "triagem", "privacidade", "explicar_score", "fora_escopo", "credito", "entrevista", "cambio", "encerrar", "ja_encerrado",
    )
})
_fluxo.add_conditional_edges(
    "triagem", destino_interno, {"conversa_publica": "conversa_publica", "credito": "credito", "cambio": "cambio", "fim": "redigir_resposta"},
)
_fluxo.add_conditional_edges("credito", destino_interno, {"entrevista": "entrevista", "fim": "redigir_resposta"})
for _no in (
    "conversa_publica", "privacidade", "explicar_score", "fora_escopo", "entrevista", "cambio", "encerrar", "ja_encerrado",
):
    _fluxo.add_edge(_no, "redigir_resposta")
_fluxo.add_edge("redigir_resposta", END)
_grafo = _fluxo.compile()


def processar_turno(
    *,
    mensagem: str,
    fase: Fase = Fase.TRIAGEM,
    contexto: Mapping[str, object] | None = None,
    banco: BancoCsv | None = None,
    classificador: Callable[[str], Intencao] | None = None,
    cotar: Callable[[str], Cotacao] | None = None,
    redator: Redator | None = None,
    acolhedor: Acolhedor | None = None,
    interprete: Interprete | None = None,
    redator_integral: RedatorIntegral | None = None,
) -> ResultadoTurno:
    """Processa uma mensagem sem compartilhar contexto com outras conversas."""
    sessao = cast(Sessao, dict(contexto or {"etapa": Etapa.CPF}))
    if len(mensagem) > LIMITE_MENSAGEM:
        if fase != Fase.ENCERRADO and sessao.get("etapa") != Etapa.ENCERRADO:
            return {
                "fase": fase,
                "resposta": f"Sua mensagem passou de {LIMITE_MENSAGEM} caracteres. Envie uma mensagem mais curta.",
                "contexto": sessao,
                "origem_resposta": "regras",
            }
        mensagem = ""
    ia_ativa = agente_ia.ia_configurada() and redator is None and acolhedor is None
    composicao = redator_integral or (agente_ia.redigir if ia_ativa else None)
    ferramentas = Ferramentas(
        banco or BancoCsv(PASTA_DADOS),
        classificador or identificar_intencao,
        cotar or consultar_cotacao,
        redator or redigir_localmente,
        acolhedor or ((lambda _evento: None) if composicao else redigir_acolhimento_identificacao),
        interprete or (agente_ia.entender if ia_ativa else None),
        composicao,
    )
    resultado = _grafo.invoke({"mensagem": mensagem, "fase": fase, "contexto": sessao}, context=ferramentas)
    return {
        "fase": resultado["fase"],
        "resposta": resultado["resposta"],
        "contexto": resultado["contexto"],
        "origem_resposta": resultado.get("origem_resposta", "regras"),
    }

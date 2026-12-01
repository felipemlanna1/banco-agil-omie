"""Reconhece respostas curtas em português de acordo com a etapa do chat."""

from decimal import Decimal
import re
from unicodedata import combining, normalize

from banco_agil.atendente import APRESENTACAO_ATENDENTE
from banco_agil.negocio import ler_dinheiro


def texto_simples(mensagem: str) -> str:
    caracteres = (char for char in normalize("NFKD", mensagem.casefold()) if not combining(char))
    return " ".join("".join(caracteres).strip().rstrip(".!?").split())


VOLTAR_OPCOES = re.compile(
    r"(?:quero |prefiro |podemos )?(?:"
    r"voltar (?:ao menu|(?:para |pras |as )?opcoes)|mudar de assunto|falar de outro assunto)"
    r"(?:,? por favor)?"
)
CORRIGIR_CPF = re.compile(r"(?:quero |preciso )?(?:corrigir|trocar) (?:o |meu )?cpf")
SAUDACAO = re.compile(
    r"(?:(?:oi|ola|bom dia|boa tarde|boa noite)(?:[!,]? (?:tudo (?:bem|bom)|como vai))?|tudo (?:bem|bom)|como vai)"
)
_SAUDACAO_INICIAL = re.compile(
    r"^(?:oi|ola|bom dia|boa tarde|boa noite)(?:[,!]?(?: tudo (?:bem|bom)| como vai))?[,.!?]* "
)
_MOTIVO_DOS_DADOS = re.compile(
    r"^(?:(?:voce pode )?me (?:explica|explicar|diz|dizer) )?"
    r"(?:por que|porque|para que|pra que|qual o motivo|qual a finalidade)\b"
)
_SERVICOS_PUBLICOS = re.compile(
    r"\b(?:quais(?: sao)? (?:os |seus |as )?(?:servicos|opcoes)|"
    r"(?:o )?que (?:voce|voces|o banco(?: agil)?) "
    r"(?:pode(?:m)? fazer|faz(?:em)?|oferece(?:m)?|(?:tem|temos) (?:ai|disponivel)))\b"
)
_TERCEIROS = (
    r"(?:(?:outros? |outras? )?(?:clientes|usuari[oa]s|correntistas)|"
    r"outr[oa] (?:cliente|usuari[oa]|correntista)|outras? (?:pessoas?|contas?)|terceir[oa]s)"
)
PEDIDO_DADOS_DE_TERCEIROS = re.compile(
    rf"\b(?:sobre |(?:dados|informac(?:ao|oes)|nomes?|contas?|cadastros?|cpfs?|limites?|saldos?|"
    rf"lista|relacao|base) (?:de|d[oa]s?) |"
    rf"(?:liste|lista|mostre|mostra|exiba|exibe|quem sao) )"
    rf"(?:tod[oa]s )?(?:[oa]s )?{_TERCEIROS}\b"
)
ESCOLHA_SERVICO = (
    "Você pode consultar seu limite, pedir um aumento de limite ou consultar a cotação de uma moeda. "
    "Qual desses serviços você quer usar?"
)
_PERGUNTA_DE_DEMO = re.compile(
    r"\b(?:como(?: e que)? funciona (?:a |essa |esta )?demo(?:nstracao)?|"
    r"(?:onde (?:estao|encontro|vejo|consigo)|quais (?:sao|seriam)) (?:os )?dados (?:ficticios|de teste)|"
    r"(?:posso|devo|preciso) usar (?:meus )?dados (?:reais|ficticios|de teste)|"
    r"(?:isso|esta|essa) e (?:uma )?demo(?:nstracao)?)\b"
)
_PERGUNTA_DE_ACESSO = re.compile(
    r"\bcomo (?:faco (?:para |pra ))?(?:me identifico|me identificar|entro|entrar|autenticar)\b"
)
_PERGUNTA_IDENTIDADE_ATENDENTE = re.compile(
    r"(?:e )?(?:quem (?:e voce|voce e)|(?:qual e |qual )?(?:o )?seu nome|como (?:voce )?se chama|"
    r"como (?:devo|posso) (?:te chamar|chamar voce)(?: aqui(?: no chat)?)?|"
    r"com quem (?:(?:eu )?estou falando|falo)(?: aqui)?(?: no chat)?)"
)
_PEDIDO_DE_LEMBRANCA = re.compile(r"\b(?:lembra|recorda)\b|^(?:(?:e|entao) )?(?:qual|quais|que|o que|quando|onde)\b")
_MENCIONADO_NA_CONVERSA = re.compile(r"\b(?:mencionei|comentei|disse|falei|contei|perguntei)\b")
_DADO_PRIVADO = re.compile(r"\b(?:cpf|cnpj|rg|senha|credencial|nascimento|documento|telefone|celular)\b")
_PERGUNTA_DE_AJUDA = re.compile(
    r"(?:como (?:isso funciona|funciona(?: (?:o banco agil|o atendimento))?|comeco|comecar)|"
    r"por onde comeco|pode me ajudar|preciso de ajuda)"
)
PEDIDO_DE_ATENDIMENTO = re.compile(
    r"\b(?:quero|queria|preciso|gostaria|posso|pode|podem|da (?:para|pra)|"
    r"quanto|qual|como|ver|consultar|aumentar|pedir|solicitar)\b.*"
    r"\b(?:limite|cartao|credito|cotacao|cambio|dolar|euro|saldo|minha conta)\b|"
    r"^(?:limite|credito|cambio|dolar|euro|cotacao(?: (?:do|da|de) .+)?|"
    r"quero (?:me identificar|me autenticar|entrar)|(?:seguir|continuar) com o atendimento)$"
)
_PREFIXOS_VALOR = {
    "valor": r"(?:quero|queria|gostaria de|prefiro|meu novo limite seria) ",
    "renda": r"(?:(?:eu )?ganho|recebo|minha renda (?:mensal )?e) ",
    "despesas": r"(?:(?:eu )?gasto|pago|minhas despesas(?: fixas)? (?:sao|dao)) ",
}
_EMPREGOS = {
    "formal": "formal", "clt": "formal", "carteira assinada": "formal",
    "trabalho de carteira assinada": "formal", "trabalho com carteira assinada": "formal",
    "autonomo": "autônomo", "autonoma": "autônomo", "mei": "autônomo",
    "trabalho por conta propria": "autônomo",
    "desempregado": "desempregado", "desempregada": "desempregado",
    "sem emprego": "desempregado", "estou sem trabalho": "desempregado",
}
_CONTAGEM_POR_EXTENSO = {"nenhum": "0", "zero": "0", "um": "1", "dois": "2", "tres": "3"}


def sem_saudacao_inicial(texto: str) -> str:
    return _SAUDACAO_INICIAL.sub("", texto)


def pergunta_sobre_historico(texto: str) -> bool:
    return bool(
        _PEDIDO_DE_LEMBRANCA.search(texto) and _MENCIONADO_NA_CONVERSA.search(texto)
        and not _DADO_PRIVADO.search(texto)
    )


def resposta_publica(texto: str) -> str | None:
    """Responde somente sobre o atendimento, sem interpretar a operação da conta."""
    if not texto:
        return f"Olá! {APRESENTACAO_ATENDENTE} Como posso ajudar?"
    if SAUDACAO.fullmatch(texto):
        if "tudo" in texto or "como vai" in texto:
            return "Olá! Tudo bem por aqui, obrigado por perguntar. Como posso ajudar?"
        saudacao = "Olá" if texto in {"oi", "ola"} else texto.capitalize()
        return f"{saudacao}! Como posso ajudar?"
    if texto in {"obrigado", "obrigada", "valeu"}:
        return "Por nada! Se tiver outra dúvida, estou por aqui."
    texto = sem_saudacao_inicial(texto)
    if _MOTIVO_DOS_DADOS.search(texto):
        if "nascimento" in texto:
            return "Uso a data de nascimento junto com o CPF para confirmar que os dois dados correspondem ao mesmo cadastro."
        if "cpf" in texto:
            return "O CPF identifica o cadastro. Eu confiro o CPF junto com a data de nascimento antes de acessar os serviços."
    if _SERVICOS_PUBLICOS.search(texto):
        return ESCOLHA_SERVICO
    if texto in {"o que e limite", "o que e limite de credito", "o que e o limite de credito"}:
        return "Limite de crédito é o valor máximo que você pode usar no crédito da sua conta."
    if texto in {"o que e cotacao", "o que e uma cotacao", "o que e cotacao de moeda"}:
        return "A cotação mostra quanto uma moeda vale em relação a outra, como o dólar em reais."
    if _PERGUNTA_DE_DEMO.search(texto):
        return "Esta é uma demonstração com dados fictícios. Você encontra os dados no botão Dados para testar."
    if _PERGUNTA_DE_ACESSO.search(texto):
        return "Para se identificar, envie seu CPF primeiro. Em seguida, eu peço sua data de nascimento para conferir os dois dados juntos."
    if _PERGUNTA_IDENTIDADE_ATENDENTE.fullmatch(texto):
        return APRESENTACAO_ATENDENTE
    if _PERGUNTA_DE_AJUDA.fullmatch(texto):
        return ESCOLHA_SERVICO
    return None


def valor_na_etapa(mensagem: str, etapa: str) -> Decimal:
    texto = texto_simples(mensagem)
    texto = re.sub(r"^" + _PREFIXOS_VALOR[etapa], "", texto)
    texto = re.sub(r" (?:reais(?: (?:por mes|mensais))?|por mes|mensais)$", "", texto)
    milhares = re.fullmatch(r"(?:r\$\s*)?([0-9]+) mil", texto)
    if milhares:
        texto = milhares[1] + "000"
    return ler_dinheiro(texto.replace("r$", "R$", 1))


def emprego_na_entrevista(mensagem: str) -> str:
    texto = re.sub(r"^(?:eu )?sou ", "", texto_simples(mensagem))
    if texto not in _EMPREGOS:
        raise ValueError("Emprego inválido.")
    return _EMPREGOS[texto]


def dependentes_na_entrevista(mensagem: str) -> int:
    texto = re.sub(r"^(?:eu )?tenho ", "", texto_simples(mensagem))
    texto = re.sub(r" dependentes?$", "", texto)
    texto = _CONTAGEM_POR_EXTENSO.get(texto, texto)
    if not re.fullmatch(r"[0-9]{1,3}", texto):
        raise ValueError("Dependentes inválidos.")
    return int(texto)

"""Interface de demonstração do Banco Ágil."""

import logging
import os
from pathlib import Path
import re

import streamlit as st

from banco_agil.atendente import NOME_ATENDENTE
from banco_agil.dados import preparar_dados
from banco_agil.fluxo import ACOES_CLIENTE, LIMITE_MENSAGEM, Etapa, Fase, processar_turno
from banco_agil.guardas_ia import omitir_identidade_declarada
from banco_agil.negocio import BancoCsv


RAIZ = Path(__file__).resolve().parent
_logger = logging.getLogger(__name__)
CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
NASCIMENTO = re.compile(r"(?<!\d)(?:\d{2}\s*/\s*\d{2}\s*/\s*\d{4}|\d{4}-\d{2}-\d{2})(?!\d)")
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\b")
TELEFONE = re.compile(
    r"(?<!\d)(?:\+55[ .-]?)?(?:\(\d{2}\)[ .-]?|\d{2}[ .-])9?\d{4}[ .-]?\d{4}(?!\d)"
)
VALOR_NUMERICO = r"\d(?:[\d./ -]*\d)?"
DATA_POR_EXTENSO = (
    r"\d{1,2}\s+de\s+(?:janeiro|fevereiro|mar[cç]o|abril|maio|junho|julho|"
    r"agosto|setembro|outubro|novembro|dezembro)(?:\s+de\s+\d{1,4})?\b"
)
CPF_DECLARADO = re.compile(
    rf"(\bcpf\b(?:\s+fict[ií]cio)?(?:\s+(?:é|e))?\s*[:=]?\s*)"
    rf"{VALOR_NUMERICO}(?!\d|\s+d[ií]gitos\b)",
    re.IGNORECASE,
)
NASCIMENTO_DECLARADO = re.compile(
    rf"(\b(?:nascimento(?:\s+(?:é|e|foi))?|nasci\s+(?:em|no dia))\s*[:=]?\s*)"
    rf"(?:{DATA_POR_EXTENSO}|{VALOR_NUMERICO})(?!\d|\s+vez(?:es)?\b)",
    re.IGNORECASE,
)
TELEFONE_DECLARADO = re.compile(
    r"(\b(?:telefone|celular)(?:\s+(?:é|e))?\s*[:=]?\s*)9?\d{4}[ .-]?\d{4}(?!\d)",
    re.IGNORECASE,
)
CPF_PARCIAL = re.compile(VALOR_NUMERICO)
NASCIMENTO_PARCIAL = re.compile(rf"(?:{DATA_POR_EXTENSO}|{VALOR_NUMERICO})", re.IGNORECASE)
RESPOSTAS_PRIVADAS = {
    "renda": "[renda informada]",
    "emprego": "[ocupação informada]",
    "despesas": "[despesas informadas]",
    "dependentes": "[dependentes informados]",
    "dividas": "[resposta informada]",
}
ATALHOS = (
    ("Consultar limite", "consultar limite"),
    ("Pedir aumento", "solicitar aumento de limite"),
    ("Ver cotação", "câmbio"),
)
ORIENTACOES_PUBLICAS = (
    ("Me identificar", "Quero me identificar"),
    ("Entender o limite", "O que é limite de crédito?"),
    ("Entender o câmbio", "O que é uma cotação?"),
)
ORIENTACAO_DE_ENTRADA = {
    Etapa.CPF: "Use o CPF fictício em Dados para testar.",
    Etapa.NASCIMENTO: "Use o formato DD/MM/AAAA.",
    Etapa.VALOR: "Informe o novo limite total em reais.",
    Etapa.CONFIRMAR_VALOR: "Confirme o pedido ou digite outro valor.",
    Etapa.RENDA: "Informe a renda mensal em reais, como R$ 4.500,00.",
    Etapa.EMPREGO: "Informe se trabalha com carteira, por conta própria ou está sem trabalho.",
    Etapa.DESPESAS: "Informe o total mensal de despesas fixas em reais.",
    Etapa.DEPENDENTES: "Informe uma quantidade inteira, a partir de zero.",
    Etapa.DIVIDAS: "Responda sim ou não.",
    Etapa.MOEDA: "Digite o nome ou o código da moeda.",
}
ETAPAS_COM_RASCUNHO = frozenset(
    {
        Etapa.NASCIMENTO,
        Etapa.VALOR,
        Etapa.CONFIRMAR_VALOR,
        Etapa.CONVITE,
        Etapa.RENDA,
        Etapa.EMPREGO,
        Etapa.DESPESAS,
        Etapa.DEPENDENTES,
        Etapa.DIVIDAS,
        Etapa.REANALISE,
        Etapa.MOEDA,
    }
)
CONFIRMACOES_DO_FLUXO = {
    Etapa.CONFIRMAR_VALOR: ("Confirmar pedido", "Cancelar pedido"),
    Etapa.CONVITE: ("Fazer entrevista", "Agora não"),
    Etapa.REANALISE: ("Reanalisar pedido", "Agora não"),
}
VOLTAR = "Quero mudar de assunto"
ENCERRAR = "Quero sair agora"
EXPLICACAO_PUBLICA = {
    "cambio": "Entender a cotação",
    "limite": "Entender o limite",
    "aumento": "Entender o aumento de limite",
}
ORIGENS_RESPOSTA = {
    "ia_local": "IA local",
    "ia_local_e_regras": "IA local + regras do atendimento",
    "regras": "regras do atendimento",
    "contingencia": "contingência do atendimento",
}


def texto_para_historico(texto: str, etapa: str | None) -> str:
    if etapa in RESPOSTAS_PRIVADAS:
        return RESPOSTAS_PRIVADAS[etapa]
    texto = EMAIL.sub("[e-mail informado]", omitir_identidade_declarada(texto))
    texto = TELEFONE.sub("[telefone informado]", texto)
    texto = TELEFONE_DECLARADO.sub(r"\1[telefone informado]", texto)
    texto = CPF_DECLARADO.sub(r"\1[CPF informado]", texto)
    texto = NASCIMENTO_DECLARADO.sub(r"\1[data informada]", texto)
    texto = NASCIMENTO.sub("[data informada]", CPF.sub("[CPF informado]", texto))
    valor = texto.strip().rstrip(".!?").strip()
    if etapa == Etapa.CPF and CPF_PARCIAL.fullmatch(valor):
        return "[CPF informado]"
    if etapa == Etapa.NASCIMENTO and NASCIMENTO_PARCIAL.fullmatch(valor):
        return "[data informada]"
    return texto


def exibir_mensagem(papel: str, texto: str, indice: int, origem: str | None) -> None:
    usuario = papel == "user"
    avatar = ":material/person:" if usuario else ":material/account_balance:"
    chave = f"mensagem_{'usuario' if usuario else 'assistente'}_{indice}"
    with st.container(key=chave), st.chat_message(papel, avatar=avatar):
        st.caption("Você" if usuario else NOME_ATENDENTE)
        if usuario:
            st.text(texto)
        else:
            st.markdown(texto.replace("$", r"\$"))
            if origem:
                with st.container(key=f"origem_resposta_{indice}"):
                    st.caption(ORIGENS_RESPOSTA[origem])


def exibir_marca() -> None:
    with st.container(
        key="marca_banco",
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
    ):
        with st.container(key="identidade_banco", horizontal=True, vertical_alignment="center"):
            with st.container(key="simbolo_banco"):
                st.markdown(":material/account_balance:")
            st.title("Banco Ágil", anchor=False)
        with st.popover("Dados para testar", icon=":material/key:"):
            st.caption("Use somente estes dados fictícios.")
            st.markdown("**CPF**")
            st.code("012.345.678-99", language=None)
            st.markdown("**Data de nascimento**")
            st.code("20/05/1990", language=None)


def escolher_servico_publico(*, sem_identificacao: bool, assunto: str | None) -> str | None:
    escolha = None
    opcoes = ORIENTACOES_PUBLICAS
    if sem_identificacao:
        explicacao = EXPLICACAO_PUBLICA.get(assunto, "Entender a identificação")
        opcoes = ((explicacao, "Como funciona?"), ("Ver outras opções", VOLTAR))
    with st.container(key="perguntas_banco", horizontal=True):
        for rotulo, mensagem in opcoes:
            if st.button(rotulo, key=f"servico-publico-{mensagem}"):
                escolha = mensagem
    return escolha


INDICADOR_DE_ESPERA = (
    '<div class="banco-progresso" role="status">'
    '<span class="banco-progresso-pontos" aria-hidden="true"><i></i><i></i><i></i></span>'
    "<span>Preparando a resposta…</span></div>"
)


def escolher_atalho(*, ocupado: bool) -> str | None:
    escolhido = None
    with st.container(key="atalhos_banco", border=True):
        st.markdown("**Escolha um serviço**")
        for coluna, (rotulo, mensagem) in zip(st.columns(len(ATALHOS)), ATALHOS, strict=True):
            if coluna.button(rotulo, key=f"atalho-{mensagem}", width="stretch", disabled=ocupado):
                escolhido = mensagem
    return escolhido


def reiniciar_conversa() -> None:
    for chave in (
        "turno",
        "historico",
        "origens_historico",
        "confirmar_reinicio",
        "mensagem_pendente",
    ):
        st.session_state.pop(chave, None)


def solicitar_reinicio(em_andamento: bool) -> None:
    if em_andamento:
        st.session_state.confirmar_reinicio = True
    else:
        reiniciar_conversa()


def oferecer_reinicio(*, em_andamento: bool, ocupado: bool) -> None:
    st.button(
        "Novo atendimento",
        key="novo-atendimento",
        width="stretch",
        icon=":material/add:",
        on_click=solicitar_reinicio,
        args=(em_andamento,),
        disabled=ocupado,
    )
    if st.session_state.get("confirmar_reinicio"):
        st.warning("Reiniciar descarta as respostas desta operação em andamento.")
        st.button(
            "Continuar atendimento",
            key="continuar-atendimento",
            width="stretch",
            on_click=st.session_state.pop,
            args=("confirmar_reinicio", None),
        )
        st.button(
            "Reiniciar conversa",
            key="confirmar-reinicio",
            type="primary",
            width="stretch",
            on_click=reiniciar_conversa,
        )


def escolher_comando(*, pode_voltar: bool, ocupado: bool) -> str | None:
    with st.container(key="controles_banco"):
        clicou_voltar = pode_voltar and st.button(
            "Voltar às opções",
            help="Cancela a operação atual",
            key="cancelar-operacao",
            width="stretch",
            icon=":material/arrow_back:",
            disabled=ocupado,
        )
        if st.button(
            "Encerrar atendimento",
            key="encerrar-atendimento",
            width="stretch",
            icon=":material/logout:",
            disabled=ocupado,
        ):
            return ENCERRAR
        return VOLTAR if clicou_voltar else None


def main() -> None:
    st.set_page_config(page_title="Banco Ágil", page_icon="🏦", layout="wide")
    st.html(RAIZ / "banco_agil" / "interface.css")
    exibir_marca()

    caminho = Path(os.getenv("BANCO_AGIL_DADOS_DIR", str(RAIZ / ".dados"))).expanduser().resolve()
    try:
        preparar_dados(origem=RAIZ / "dados_exemplo", destino=caminho)
    except OSError:
        st.error("A base de atendimento está indisponível. Tente novamente mais tarde.")
        return

    banco = BancoCsv(caminho)
    if "turno" not in st.session_state:
        inicial = processar_turno(mensagem="", banco=banco)
        st.session_state.turno = inicial
        st.session_state.historico = [("assistant", inicial["resposta"])]

    turno = st.session_state.turno
    historico = st.session_state.historico
    origens = st.session_state.setdefault("origens_historico", {})
    ocupado = "mensagem_pendente" in st.session_state
    contexto = turno["contexto"]
    etapa = contexto.get("etapa")
    aguardando_cpf = etapa == Etapa.CPF and contexto.get("identificacao_solicitada", False)
    autenticado = bool(contexto.get("cpf"))
    encerrado = turno["fase"] == Fase.ENCERRADO
    opcoes_pendentes = contexto.get("opcoes_pendentes", ())
    escolha_pendente = bool(opcoes_pendentes)
    assunto_livre = autenticado and etapa == Etapa.ASSUNTO and not escolha_pendente
    botoes_da_etapa = CONFIRMACOES_DO_FLUXO.get(etapa)
    if contexto.get("emprego_pendente") or contexto.get("valor_entrevista_pendente") is not None:
        botoes_da_etapa = ("Confirmar dado", "Corrigir dado")

    with st.container(key="painel_banco"):
        coluna_chat, coluna_apoio = st.columns([3, 1], gap="small")
    with coluna_chat, st.container(key="conversa_banco"):
        with st.container(key="cabecalho_banco"):
            st.header("Atendimento", anchor=False)
            st.caption(f"{NOME_ATENDENTE} · Assistente virtual")
        servico_publico = None
        confirmacao = None
        with st.container(key="historico_banco", height=410, border=False, autoscroll=True):
            with st.container(key="mensagens_banco"):
                for indice, (papel, texto) in enumerate(historico):
                    exibir_mensagem(papel, texto, indice, origens.get(indice))
            rodape_do_historico = st.empty()
            if ocupado:
                rodape_do_historico.html(INDICADOR_DE_ESPERA)
            elif not encerrado and autenticado and len(opcoes_pendentes) == 1:
                acao = ACOES_CLIENTE[opcoes_pendentes[0]]
                with rodape_do_historico.container(horizontal=True):
                    if st.button(f"Sim, quero {acao}", key="confirmar-operacao"):
                        confirmacao = "sim"
                    if st.button("Agora não", key="recusar-operacao"):
                        confirmacao = "não"
            elif not encerrado and autenticado and botoes_da_etapa:
                aceitar, recusar = botoes_da_etapa
                with rodape_do_historico.container(horizontal=True):
                    if st.button(aceitar, key="aceitar-etapa"):
                        confirmacao = "sim"
                    if st.button(recusar, key="recusar-etapa"):
                        confirmacao = "não"
            elif not encerrado and not autenticado and etapa == Etapa.CPF and not aguardando_cpf:
                with rodape_do_historico.container():
                    servico_publico = escolher_servico_publico(
                        sem_identificacao=contexto.get("identificacao_recusada", False),
                        assunto=contexto.get("assunto_identificacao"),
                    )
        atalho = escolher_atalho(ocupado=ocupado) if assunto_livre else None
        with st.container(key="entrada_banco"):
            if encerrado:
                st.button(
                    "Novo atendimento",
                    key="novo-apos-encerramento",
                    type="primary",
                    icon=":material/add:",
                    on_click=reiniciar_conversa,
                )
            dica_de_entrada = st.empty()
            orientacao = ORIENTACAO_DE_ENTRADA.get(etapa)
            if (
                orientacao
                and not encerrado
                and not ocupado
                and (etapa != Etapa.CPF or aguardando_cpf)
            ):
                dica_de_entrada.caption(orientacao)
            entrada = st.chat_input(
                "Digite sua mensagem",
                disabled=encerrado or ocupado,
                max_chars=LIMITE_MENSAGEM,
            )

    comando = None
    with coluna_apoio, st.container(key="apoio_banco"):
        st.subheader("Sua sessão", anchor=False)
        if encerrado:
            st.badge("Sessão encerrada", color="gray", icon=":material/check_circle:")
        else:
            if autenticado:
                st.badge("Sessão identificada", color="green", icon=":material/verified_user:")
            else:
                st.badge("Identificação pendente", color="gray", icon=":material/person:")
            oferecer_reinicio(
                em_andamento=etapa in ETAPAS_COM_RASCUNHO or escolha_pendente, ocupado=ocupado
            )
            comando = escolher_comando(
                pode_voltar=autenticado and not assunto_livre, ocupado=ocupado
            )
        st.divider()
        rotulo_de_origem = st.empty()
        if len(historico) > 1 and not ocupado:
            origem = ORIGENS_RESPOSTA[turno.get("origem_resposta", "regras")]
            rotulo_de_origem.caption(f"Última resposta · {origem}")
        st.caption("Demonstração. O CPF e a data de nascimento aparecem mascarados no histórico.")

    if ocupado:
        mensagem = st.session_state.pop("mensagem_pendente")
        try:
            novo = processar_turno(
                mensagem=mensagem,
                fase=turno["fase"],
                contexto=contexto,
                banco=banco,
            )
        except Exception as erro:
            _logger.error("Falha ao processar turno do atendimento: %s", type(erro).__name__)
            novo = {
                **turno,
                "origem_resposta": "regras",
                "resposta": "Houve uma falha neste turno. Confira o estado da sua solicitação antes de continuar.",
            }
        # O executor é serial. Registra o resultado antes do próximo ponto de rerun.
        turno.update(novo)
        origens[len(historico)] = novo["origem_resposta"]
        historico.append(("assistant", novo["resposta"]))
        st.rerun()

    mensagem = comando or entrada or atalho or servico_publico or confirmacao
    if mensagem:
        st.session_state.pop("confirmar_reinicio", None)
        st.session_state.mensagem_pendente = mensagem
        historico.append(("user", comando or texto_para_historico(mensagem, etapa)))
        st.rerun()


if __name__ == "__main__":
    main()

"""Interface de demonstração do Banco Ágil."""

import os
from pathlib import Path
import re

import streamlit as st

from banco_agil.dados import preparar_dados
from banco_agil.fluxo import LIMITE_MENSAGEM, Etapa, Fase, processar_turno
from banco_agil.negocio import BancoCsv


RAIZ = Path(__file__).resolve().parent
CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
NASCIMENTO = re.compile(r"(?<!\d)(?:\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})(?!\d)")
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\b")
TELEFONE = re.compile(r"(?<!\d)(?:\+55[ .-]?)?(?:\(\d{2}\)[ .-]?|\d{2}[ .-])9?\d{4}[ .-]?\d{4}(?!\d)")
VALOR_NUMERICO = r"\d(?:[\d./ -]*\d)?"
DATA_POR_EXTENSO = (
    r"\d{1,2}\s+de\s+(?:janeiro|fevereiro|mar[cç]o|abril|maio|junho|julho|"
    r"agosto|setembro|outubro|novembro|dezembro)(?:\s+de\s+\d{1,4})?\b"
)
CPF_DECLARADO = re.compile(
    rf"(\bcpf\b(?:\s+(?:é|e))?\s*[:=]?\s*){VALOR_NUMERICO}(?!\d|\s+d[ií]gitos\b)",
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
    "renda": "[renda informada]", "emprego": "[ocupação informada]",
    "despesas": "[despesas informadas]", "dependentes": "[dependentes informados]",
    "dividas": "[resposta informada]",
}
ATALHOS = (
    ("Consultar limite", "consultar limite"),
    ("Pedir aumento", "solicitar aumento de limite"),
    ("Ver cotação", "câmbio"),
)
ETAPAS_COM_RASCUNHO = frozenset({
    Etapa.NASCIMENTO, Etapa.VALOR, Etapa.CONVITE, Etapa.RENDA, Etapa.EMPREGO,
    Etapa.DESPESAS, Etapa.DEPENDENTES, Etapa.DIVIDAS, Etapa.REANALISE, Etapa.MOEDA,
})
VOLTAR = "Quero mudar de assunto"
ENCERRAR = "Quero sair agora"


def texto_para_historico(texto: str, etapa: str | None) -> str:
    if etapa in RESPOSTAS_PRIVADAS:
        return RESPOSTAS_PRIVADAS[etapa]
    texto = EMAIL.sub("[e-mail informado]", texto)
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


def exibir_mensagem(papel: str, texto: str) -> None:
    with st.chat_message(papel):
        if papel == "user":
            st.text(texto)
        else:
            st.markdown(texto.replace("$", r"\$"))


def escolher_atalho() -> str | None:
    escolhido = None
    with st.container(key="atalhos_banco", border=True):
        st.markdown("**Escolha um serviço**")
        for coluna, (rotulo, mensagem) in zip(st.columns(len(ATALHOS)), ATALHOS, strict=True):
            if coluna.button(rotulo, key=f"atalho-{mensagem}", width="stretch"):
                escolhido = mensagem
    return escolhido


def reiniciar_conversa() -> None:
    for chave in ("turno", "historico", "confirmar_reinicio"):
        st.session_state.pop(chave, None)


def solicitar_reinicio(em_andamento: bool) -> None:
    if em_andamento:
        st.session_state.confirmar_reinicio = True
    else:
        reiniciar_conversa()


def oferecer_reinicio(*, em_andamento: bool) -> None:
    st.button(
        "Novo atendimento", key="novo-atendimento", width="stretch",
        on_click=solicitar_reinicio, args=(em_andamento,),
    )
    if st.session_state.get("confirmar_reinicio"):
        st.warning("Reiniciar descarta as respostas desta operação em andamento.")
        st.button(
            "Continuar atendimento", key="continuar-atendimento", width="stretch",
            on_click=st.session_state.pop, args=("confirmar_reinicio", None),
        )
        st.button(
            "Reiniciar conversa", key="confirmar-reinicio", type="primary", width="stretch",
            on_click=reiniciar_conversa,
        )


def escolher_comando(*, pode_voltar: bool) -> str | None:
    with st.container(key="controles_banco"):
        if pode_voltar:
            voltar, encerrar = st.columns(2)
            clicou_voltar = voltar.button(
                "Voltar às opções", help="Cancela a operação atual", key="cancelar-operacao", width="stretch",
            )
        else:
            encerrar = st
            clicou_voltar = False
        if encerrar.button("Encerrar atendimento", key="encerrar-atendimento"):
            return ENCERRAR
        return VOLTAR if clicou_voltar else None


def main() -> None:
    st.set_page_config(page_title="Banco Ágil", page_icon="▣", layout="centered")
    st.html("""
    <style>
      [data-testid="stMainBlockContainer"] {
        max-width: 50rem;
        padding-top: 3.4rem;
        padding-inline: clamp(1rem, 4vw, 2.5rem);
      }
      [data-testid="stSidebar"] { border-right: 1px solid #cddfd8; }
      [data-testid="stAppDeployButton"] { display: none; }
      .st-key-cabecalho_banco {
        background: linear-gradient(130deg, #e8f5ee, #f8fcf9 76%);
        border: 1px solid #bcdacd;
        border-top: 4px solid #087560;
        border-radius: 1rem;
        padding: clamp(1rem, 4vw, 1.9rem);
        margin-bottom: .45rem;
        gap: .28rem;
      }
      .st-key-cabecalho_banco h1 {
        font-size: clamp(2.1rem, 7vw, 3.2rem);
        letter-spacing: -.045em;
        line-height: 1.02;
        padding-block: .15rem .23rem;
      }
      .st-key-cabecalho_banco [data-testid="stCaptionContainer"] p {
        color: #245949;
        line-height: 1.45;
      }
      [data-testid="stChatMessage"] {
        background: #fff;
        border: 1px solid #dce9e3;
        border-radius: 1rem;
        padding: .95rem 1rem;
      }
      [data-testid="stChatMessage"] p { line-height: 1.55; }
      [data-testid="stChatMessage"] [data-testid="stText"] { white-space: pre-wrap; overflow-wrap: anywhere; }
      .st-key-atalhos_banco button, .st-key-controles_banco button { min-height: 2.75rem; }
      button:focus-visible, textarea:focus-visible {
        outline: 2px solid #087560;
        outline-offset: 2px;
      }
      @media (max-width: 600px) {
        [data-testid="stMainBlockContainer"] { padding-top: 3.1rem; }
        [data-testid="stChatMessage"] { padding: .7rem .75rem; }
        .st-key-atalhos_banco [data-testid="stHorizontalBlock"],
        .st-key-controles_banco [data-testid="stHorizontalBlock"] { flex-wrap: wrap; gap: .4rem; }
        .st-key-atalhos_banco [data-testid="stColumn"],
        .st-key-controles_banco [data-testid="stColumn"] { min-width: min(10rem, 100%); }
      }
    </style>
    """)
    with st.container(key="cabecalho_banco"):
        st.caption("Demonstração · dados fictícios")
        st.title("Banco Ágil", anchor=False)
        st.caption("Assistente virtual")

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
    contexto = turno["contexto"]
    etapa = contexto.get("etapa")
    autenticado = bool(contexto.get("cpf"))
    encerrado = turno["fase"] == Fase.ENCERRADO
    escolha_pendente = bool(contexto.get("opcoes_pendentes"))
    assunto_livre = autenticado and etapa == Etapa.ASSUNTO and not escolha_pendente

    with st.sidebar:
        st.header("Atendimento", anchor=False)
        if encerrado:
            st.caption("Sessão encerrada")
        else:
            st.caption("Sessão identificada" if autenticado else "Identificação pendente")
            oferecer_reinicio(em_andamento=etapa in ETAPAS_COM_RASCUNHO or escolha_pendente)
        st.divider()
        st.subheader("Dados para testar", anchor=False)
        st.markdown("**CPF** `012.345.678-99`  \n**Nascimento** `20/05/1990`")
        st.caption("Use os dados fictícios acima nesta demonstração local.")

    for papel, texto in st.session_state.historico:
        exibir_mensagem(papel, texto)

    if encerrado:
        st.button("Novo atendimento", key="novo-apos-encerramento", type="primary", on_click=reiniciar_conversa)

    atalho = escolher_atalho() if assunto_livre else None
    comando = escolher_comando(pode_voltar=autenticado and not assunto_livre) if not encerrado else None
    entrada = st.chat_input("Digite sua mensagem", disabled=encerrado, max_chars=LIMITE_MENSAGEM)
    mensagem = comando or entrada or atalho
    if mensagem:
        novo = processar_turno(mensagem=mensagem, fase=turno["fase"], contexto=contexto, banco=banco)
        st.session_state.turno = novo
        st.session_state.pop("confirmar_reinicio", None)
        st.session_state.historico.extend([
            ("user", comando or texto_para_historico(mensagem, etapa)),
            ("assistant", novo["resposta"]),
        ])
        st.rerun()


if __name__ == "__main__":
    main()

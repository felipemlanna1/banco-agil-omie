"""Interface de demonstração do Banco Ágil."""

import os
from pathlib import Path
import re

import streamlit as st

from banco_agil.dados import preparar_dados
from banco_agil.fluxo import Etapa, Fase, processar_turno
from banco_agil.negocio import BancoCsv


RAIZ = Path(__file__).resolve().parent
CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
NASCIMENTO = re.compile(r"(?<!\d)(?:\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})(?!\d)")
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\b")
TELEFONE = re.compile(r"(?<!\d)(?:\+55[ .-]?)?(?:\(\d{2}\)[ .-]?|\d{2}[ .-])9?\d{4}[ .-]\d{4}(?!\d)")
RESPOSTAS_PRIVADAS = {
    "cpf": "[CPF informado]", "nascimento": "[data informada]",
    "renda": "[renda informada]", "emprego": "[ocupação informada]",
    "despesas": "[despesas informadas]", "dependentes": "[dependentes informados]",
    "dividas": "[resposta informada]",
}
ROTULOS_FASE = {
    Fase.TRIAGEM: "Triagem",
    Fase.CREDITO: "Crédito",
    Fase.ENTREVISTA: "Entrevista de crédito",
    Fase.CAMBIO: "Câmbio",
    Fase.ENCERRADO: "Atendimento encerrado",
}
ATALHOS = (
    ("Consultar limite", "consultar limite"),
    ("Pedir aumento", "solicitar aumento de limite"),
    ("Ver cotação", "câmbio"),
)


def texto_para_historico(texto: str, etapa: str | None) -> str:
    if etapa in RESPOSTAS_PRIVADAS:
        return RESPOSTAS_PRIVADAS[etapa]
    texto = EMAIL.sub("[e-mail informado]", texto)
    texto = TELEFONE.sub("[telefone informado]", texto)
    return NASCIMENTO.sub("[data informada]", CPF.sub("[CPF informado]", texto))


def exibir_mensagem(papel: str, texto: str) -> None:
    with st.chat_message(papel):
        if papel == "user":
            st.text(texto)
        else:
            st.markdown(texto.replace("$", r"\$"))


def escolher_atalho() -> str | None:
    escolhido = None
    with st.container(border=True):
        st.caption("Como posso ajudar?")
        for coluna, (rotulo, mensagem) in zip(st.columns(len(ATALHOS)), ATALHOS, strict=True):
            if coluna.button(rotulo, key=f"atalho-{mensagem}", width="stretch"):
                escolhido = mensagem
    return escolhido


def main() -> None:
    st.set_page_config(page_title="Banco Ágil", page_icon="▣", layout="centered")
    st.html("""
    <style>
      [data-testid="stMainBlockContainer"] { max-width: 49rem; }
      [data-testid="stSidebar"] { border-right: 1px solid #cddfd8; }
      [data-testid="stChatMessage"] { border: 1px solid #dce9e3; border-radius: 1rem; margin-bottom: .65rem; }
      [data-testid="stChatMessage"] p { line-height: 1.55; }
      [data-testid="stChatMessage"] [data-testid="stText"] { white-space: pre-wrap; overflow-wrap: anywhere; }
    </style>
    """)
    st.title("Banco Ágil")

    caminho = Path(os.getenv("BANCO_AGIL_DADOS_DIR", str(RAIZ / ".dados"))).expanduser().resolve()
    try:
        preparar_dados(origem=RAIZ / "dados_exemplo", destino=caminho)
    except OSError:
        st.error("A base de atendimento está indisponível. Tente novamente mais tarde.")
        return

    banco = BancoCsv(caminho)
    with st.sidebar:
        st.header("Atendimento")
        if st.button("Novo atendimento", width="stretch"):
            st.session_state.pop("turno", None)
            st.session_state.pop("historico", None)
            st.rerun()
        st.subheader("Acesso de demonstração")
        st.markdown("CPF `012.345.678-99`  \nNascimento `20/05/1990`")
        st.caption("Use somente os dados fictícios desta demonstração.")

    if "turno" not in st.session_state:
        inicial = processar_turno(mensagem="", banco=banco)
        st.session_state.turno = inicial
        st.session_state.historico = [("assistant", inicial["resposta"])]

    turno = st.session_state.turno
    contexto = turno["contexto"]
    escolhendo_assunto = contexto.get("etapa") == Etapa.ASSUNTO and "cpf" in contexto
    rotulo = "Escolha de assunto" if escolhendo_assunto else ROTULOS_FASE[turno["fase"]]
    st.caption(f"Assistente virtual · {rotulo}")

    for papel, texto in st.session_state.historico:
        exibir_mensagem(papel, texto)

    disponivel = escolhendo_assunto and not contexto.get("opcoes_pendentes")
    atalho = escolher_atalho() if disponivel else None
    mensagem = st.chat_input("Digite sua mensagem", disabled=turno["fase"] == Fase.ENCERRADO)
    mensagem = mensagem or atalho
    if mensagem:
        novo = processar_turno(mensagem=mensagem, fase=turno["fase"], contexto=contexto, banco=banco)
        st.session_state.turno = novo
        st.session_state.historico.extend([
            ("user", texto_para_historico(mensagem, contexto.get("etapa"))),
            ("assistant", novo["resposta"]),
        ])
        st.rerun()


if __name__ == "__main__":
    main()

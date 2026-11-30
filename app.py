"""Interface de demonstração do Banco Ágil."""

import os
from pathlib import Path
import re

import streamlit as st

from banco_agil.dados import preparar_dados
from banco_agil.fluxo import Fase, processar_turno
from banco_agil.negocio import BancoCsv


RAIZ = Path(__file__).resolve().parent
CPF = re.compile(r"(?<!\d)\d{3}\.?\d{3}\.?\d{3}-?\d{2}(?!\d)")
NASCIMENTO = re.compile(r"(?<!\d)(?:\d{2}/\d{2}/\d{4}|\d{4}-\d{2}-\d{2})(?!\d)")
RESPOSTAS_PRIVADAS = {
    "cpf": "[CPF informado]", "nascimento": "[data informada]",
    "renda": "[renda informada]", "despesas": "[despesas informadas]", "dividas": "[resposta informada]",
}


def texto_para_historico(texto: str, etapa: str | None) -> str:
    if etapa in RESPOSTAS_PRIVADAS:
        return RESPOSTAS_PRIVADAS[etapa]
    return NASCIMENTO.sub("[data informada]", CPF.sub("[CPF informado]", texto))


def exibir_mensagem(papel: str, texto: str) -> None:
    with st.chat_message(papel):
        st.markdown(texto.replace("$", r"\$"))


def main() -> None:
    st.set_page_config(page_title="Banco Ágil", page_icon="▣", layout="centered")
    st.title("Banco Ágil")
    st.caption("Atendimento bancário demonstrativo")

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

    for papel, texto in st.session_state.historico:
        exibir_mensagem(papel, texto)

    turno = st.session_state.turno
    mensagem = st.chat_input("Digite sua mensagem", disabled=turno["fase"] == Fase.ENCERRADO)
    if mensagem:
        novo = processar_turno(mensagem=mensagem, fase=turno["fase"], contexto=turno["contexto"], banco=banco)
        st.session_state.turno = novo
        st.session_state.historico.extend([
            ("user", texto_para_historico(mensagem, turno["contexto"].get("etapa"))),
            ("assistant", novo["resposta"]),
        ])
        st.rerun()


if __name__ == "__main__":
    main()

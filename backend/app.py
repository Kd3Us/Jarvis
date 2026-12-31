"""Echo analysis screen (Streamlit).

Run from the repo root:  streamlit run backend/app.py

- The uploaded PDF stays in memory (never written to disk) and goes to run_analysis.
- The model comes from providers.factory (LLM_PROVIDER, one model per role, JAR-02), built
  only when the user starts an analysis. Tests inject a fake provider through
  st.session_state["llm"] (then used by every agent).
- The result lives in st.session_state: a button never reruns the analysis.
  A new PDF clears the previous result and its approval.
- Text from the model, the PDF or a saved file goes through escape_markdown:
  no active link or image, never any HTML.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import streamlit as st

BACKEND = Path(__file__).resolve().parent
if str(BACKEND) not in sys.path:  # `streamlit run backend/app.py` from the repo root
    sys.path.insert(0, str(BACKEND))

from agents.agent import approve, reject
from agents.orchestrator import run_analysis
from agents.project_file import loads_any
from agents.report import REPORT_FILE_NAME, build_report_markdown
from agents.saved_analysis import dumps_analysis, loads_analysis
from analysis_view import (
    GENERIC_ERROR_MESSAGE,
    ProgressLLM,
    answer_text,
    check_upload,
    error_message,
    escape_markdown,
    fictitious_notice,
    file_identity,
    grouped_findings,
    is_saved,
    pending_rows,
    progress_label,
    report_available,
    setup_error_message,
    trace_problems,
    trace_rows,
)

log = logging.getLogger("echo.app")

REPO_ROOT = BACKEND.parent
EXAMPLE_FILE = REPO_ROOT / "data" / "analyse_exemple_fictive.json"
REQUEST = ("Voici le bilan de mon entreprise. "
           "Dis-moi ce qui va bien, ce qui va mal et quoi faire.")
SAVED_FILE_NAME = "analyse_echo.json"


# --- session state ----------------------------------------------------------------------------


def set_result(result) -> None:
    st.session_state.result = result
    st.session_state.pop("decision_error", None)
    st.session_state.pop("load_error", None)


def clear_result() -> None:
    for key in ("result", "decision_error"):
        st.session_state.pop(key, None)


def get_llm():
    """Provider of the session: injected by tests, else built once from the .env (orchestrator
    role), with the providers of the other roles in st.session_state["llm_for_role"]."""
    if "llm" not in st.session_state:
        from dotenv import load_dotenv
        from providers.factory import RoleLLMs, build_llm

        load_dotenv(REPO_ROOT / ".env")
        st.session_state.llm = build_llm("orchestrateur")
        st.session_state.llm_for_role = RoleLLMs()
    return st.session_state.llm


# --- new analysis -----------------------------------------------------------------------------


def checked_document():
    """The uploaded PDF, checked once per file: ``{name: bytes}`` or None."""
    uploaded = st.file_uploader("Bilan de l'entreprise (un PDF, 5 Mo et 20 pages au plus)",
                                type=["pdf"], key="document")
    if uploaded is None:
        return None
    data = uploaded.getvalue()
    identity = file_identity(uploaded.name, data)
    if st.session_state.get("document_id") != identity:
        st.session_state.document_id = identity
        st.session_state.document_check = check_upload(uploaded.name, data)
        clear_result()   # a new PDF: the previous result and its approval are gone
    documents, error = st.session_state.document_check
    if error:
        st.error(escape_markdown(error))
        return None
    st.caption(escape_markdown(f"Prêt à analyser : {uploaded.name}. Le fichier reste en mémoire, "
                               "il n'est jamais enregistré."))
    return documents


def running_label() -> str:
    """Status line while the analysis runs (the 3-minute estimate is measured on free Groq only)."""
    import config

    try:
        groq_active = config.provider() == config.PROVIDER_GROQ
    except ValueError:
        groq_active = False
    return "Analyse en cours : environ 3 minutes sur le compte Groq gratuit…" if groq_active else "Analyse en cours…"


def start_analysis(documents: dict[str, bytes]) -> None:
    try:
        llm = get_llm()
    except Exception as exc:  # noqa: BLE001 - readable message, never a traceback
        log.warning("llm_setup_failed error=%s", type(exc).__name__)
        st.error(setup_error_message(exc))
        return

    with st.status(running_label(), expanded=True) as status:
        def on_progress(agent: str, call_number: int) -> None:
            status.write(escape_markdown(progress_label(agent, call_number)))

        try:
            progress = ProgressLLM(llm, on_progress)
            roles = st.session_state.get("llm_for_role")
            llm_for_role = (lambda role: progress.wrap(roles(role))) if roles is not None else None
            result = run_analysis(REQUEST, progress, documents=documents, llm_for_role=llm_for_role)
        except Exception as exc:  # noqa: BLE001 - run_analysis raises only on a programming error
            log.error("analysis_crashed error=%s", type(exc).__name__)
            status.update(label="Analyse interrompue", state="error", expanded=False)
            st.error(GENERIC_ERROR_MESSAGE)
            return
        if result.error_code:
            status.update(label="Analyse arrêtée : voir le message ci-dessous", state="error", expanded=False)
        else:
            status.update(label=f"Analyse terminée : {result.llm_calls} appels au modèle",
                          state="complete", expanded=False)
    set_result(result)


def show_new_analysis() -> None:
    st.subheader("Nouvelle analyse")
    documents = checked_document()
    if st.button("Lancer l'analyse", key="analyse", type="primary", disabled=documents is None):
        start_analysis(documents)


# --- saved analysis ---------------------------------------------------------------------------


def load_saved(uploaded) -> None:
    data = uploaded.getvalue()
    marker = file_identity(uploaded.name, data)
    if st.session_state.get("saved_marker") == marker:
        return  # already loaded: keep the decisions taken since
    st.session_state.saved_marker = marker
    try:
        set_result(loads_any(data))
    except UnicodeDecodeError:
        st.session_state.load_error = "Analyse enregistrée illisible : le fichier n'est pas un texte UTF-8."
    except ValueError as exc:
        message = str(exc)
        st.session_state.load_error = message[:1].upper() + message[1:]


def load_example() -> None:
    try:
        set_result(loads_analysis(EXAMPLE_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        log.warning("example_unreadable error=%s", type(exc).__name__)
        st.session_state.load_error = "Exemple fictif introuvable ou illisible."


def show_saved_analysis() -> None:
    st.subheader("Analyse enregistrée")
    saved = st.file_uploader("Fichier JSON produit par --save ou par le bouton « Enregistrer l'analyse »",
                             type=["json"], key="saved")
    if saved is not None:
        load_saved(saved)
    if st.button("Essayer avec l'exemple fictif", key="example"):
        load_example()
    if "load_error" in st.session_state:
        st.error(escape_markdown(st.session_state.load_error))


# --- result -----------------------------------------------------------------------------------


def decide(decision, index: int) -> None:
    """Approve or reject a pending action (button callback, runs before the rerun)."""
    try:
        decision(st.session_state.result.state, index)
    except Exception as exc:  # noqa: BLE001 - shown to the user, never crashes the screen
        log.warning("decision_failed error=%s", type(exc).__name__)
        st.session_state.decision_error = "Action impossible : elle n'a pas pu être exécutée."


def answer_markdown(text: str) -> str:
    """The answer escaped; only its « ## » section titles become bold (our own markup)."""
    lines = [f"**{escape_markdown(line[3:])}**" if line.startswith("## ") else escape_markdown(line)
             for line in text.splitlines()]
    return "  \n".join(lines)


def show_findings(result) -> None:
    st.header("Constats")
    for title, rows in grouped_findings(result):
        st.subheader(title)
        if rows:
            st.dataframe(rows, hide_index=True)
        else:
            st.caption("Aucun constat.")


def show_pending(result) -> None:
    rows = pending_rows(result)
    if not rows:
        return
    st.header("Validation humaine")
    for row in rows:
        index = row["N°"]
        st.markdown(escape_markdown(f"{row['Outil']} (agent {row['Agent']}) : {row['Statut']}"))
        st.caption(escape_markdown(f"Arguments : {row['Arguments']}"))
        if row["Statut"] == "en attente":
            left, right = st.columns(2)
            left.button("Approuver", key=f"approve_{index}", on_click=decide, args=(approve, index))
            right.button("Refuser", key=f"reject_{index}", on_click=decide, args=(reject, index))
    if "decision_error" in st.session_state:
        st.error(st.session_state.decision_error)
    if report_available(result):
        st.download_button("Télécharger le rapport (Markdown)", build_report_markdown(result),
                           file_name=REPORT_FILE_NAME, mime="text/markdown", key="report")
    else:
        st.caption("Le rapport se télécharge une fois l'export approuvé.")


def show_trace(result) -> None:
    problems = trace_problems(result)
    if problems:
        st.warning(escape_markdown("Erreurs dans la trace :\n" + "\n".join(problems)))
    with st.expander("Trace : agents et outils appelés, dans l'ordre"):
        if result.trace:
            st.dataframe(trace_rows(result), hide_index=True)
            st.caption("Chaque ligne est écrite à la fin de son appel : un agent apparaît après ses outils.")
        else:
            st.caption("Aucune étape enregistrée.")
        st.caption(f"{result.llm_calls} appels au modèle, {result.usage.total_tokens} tokens.")


def show_result(result) -> None:
    if is_saved(result):
        st.info("**Analyse enregistrée** : ce résultat a été rechargé, ce n'est pas une nouvelle analyse. "
                "Aucun appel au modèle.")
    error = error_message(result)
    if error:
        st.error(escape_markdown(error))
    elif result.incomplete:
        st.warning("Analyse incomplète : un agent n'a pas terminé. Les constats affichés restent sourcés.")
    notice = fictitious_notice(result)
    if notice:
        st.warning(escape_markdown(notice))

    st.header("Synthèse et limites")
    body = answer_text(result)
    if body:
        st.markdown(answer_markdown(body))
    else:
        st.caption("Pas de synthèse.")

    show_findings(result)
    show_pending(result)
    show_trace(result)
    if result.documents:
        st.caption(escape_markdown("Documents analysés : "
                                   + ", ".join(f"{d.name} ({d.pages} pages)" for d in result.documents)))
    if not result.error_code and not result.incomplete:
        st.download_button("Enregistrer l'analyse (JSON, mode secours)", dumps_analysis(result),
                           file_name=SAVED_FILE_NAME, mime="application/json", key="save_analysis")


# --- page -------------------------------------------------------------------------------------


def main() -> None:
    st.set_page_config(page_title="Echo — analyse", layout="wide")
    st.title("Echo — analyse financière")
    st.caption("Déposez le bilan : les agents disent ce qui va bien, ce qui va mal et quoi faire, "
               "avec la source de chaque constat. L'export du rapport attend votre validation.")
    new_column, saved_column = st.columns(2)
    with new_column:
        show_new_analysis()
    with saved_column:
        show_saved_analysis()
    if "result" in st.session_state:
        st.divider()
        show_result(st.session_state.result)


try:
    main()
except Exception as exc:
    log.exception("screen_failed error=%s", type(exc).__name__)
    st.error(GENERIC_ERROR_MESSAGE)

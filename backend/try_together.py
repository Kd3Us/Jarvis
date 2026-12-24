"""Live check of the Together AI models considered for Jarvis (ticket JAR-02, not a pytest test).

Usage, from the repo root:
    python backend/try_together.py                       # all tests, vision skipped
    python backend/try_together.py --image chemin.png    # all tests, vision included

Needs TOGETHER_API_KEY in the environment or in the repo .env (the key is never printed).
Standard library only for the HTTP calls (urllib), python-dotenv to read the .env like
the other try_*.py scripts. Generated audio goes to the system temp directory, never
into the repo.

Qwen/Qwen4-Max only accepts streaming requests ("streaming_required"): its chat tests go
through ``Client.stream_chat`` (SSE), which also measures the time to the first fragment.

For every test: OK / ÉCHEC / IGNORÉ, duration, HTTP status of each call, error body
truncated to 300 characters, and the rate-limit headers (name containing "ratelimit"
or "retry"). Test 9 (French voice) runs before test 8 (STT) so that its audio can be
transcribed; the summary table lists the tests in numeric order.
"""

from __future__ import annotations

import argparse
import base64
import http.client
import json
import mimetypes
import os
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[1]
API_BASE = "https://api.together.ai/v1"
CHAT_URL = f"{API_BASE}/chat/completions"
SPEECH_URL = f"{API_BASE}/audio/speech"
TRANSCRIPTION_URL = f"{API_BASE}/audio/transcriptions"
TIMEOUT_S = 120
ERROR_BODY_MAX = 300
USER_AGENT = "jarvis-try-together/1.0"
IMAGE_MAX_BYTES = 4 * 1024 * 1024
TOOL_MAX_TOKENS = 1024
VISION_MAX_TOKENS = 1024
REASONING_FIELDS = ("reasoning", "reasoning_content")

CHAT_MODEL = "Qwen/Qwen4-Max"
INKLING_MODEL = "thinkingmachines/Inkling-2-Small"
DEEPSEEK_MODEL = "deepseek-ai/DeepSeek-V4.1-Flash-1017"
TTS_MODEL = "hexgrad/Kokoro-82M"
STT_MODEL = "openai/whisper-large-v3"
TTS_VOICE = "af_heart"
TTS_VOICE_FR = "ff_siwis"

SIMPLE_PROMPT = "Réponds par OK."
TOOL_PROMPT = "Combien font 1083000 / 5000000 * 365 ? Utilise l'outil."
FAKE_TOOL_RESULT = "79.06"
VISION_PROMPT = "Quel est le total de l'actif de ce bilan pour l'exercice N ? Réponds avec le chiffre uniquement."
TTS_TEXT = "Bonjour, voici la synthèse de votre analyse."
LONG_SENTENCE = (
    "Pour améliorer votre trésorerie dans les prochains mois, nous vous recommandons de relancer "
    "systématiquement les factures échues, de proposer un escompte pour paiement anticipé à vos "
    "principaux clients et de renégocier les conditions de règlement avec vos fournisseurs les plus importants."
)
FRENCH_SENTENCES = (
    "Bonjour, voici la synthèse détaillée de votre analyse financière.",
    "Votre délai moyen de paiement clients atteint 79,06 jours, nettement au-dessus de la moyenne du secteur.",
    LONG_SENTENCE,
    "Ces données sont fictives et servent uniquement à tester la synthèse vocale.",
    "Bonne journée et à bientôt.",
)
TTS_TEXT_FR = " ".join(FRENCH_SENTENCES)

CALCULATOR_TOOL = {
    "type": "function",
    "function": {
        "name": "calculer",
        "description": "Évalue une expression arithmétique et renvoie le résultat numérique.",
        "parameters": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Expression arithmétique à évaluer, par exemple « 2 * (3 + 4) ».",
                },
            },
            "required": ["expression"],
        },
    },
}


@dataclass
class HttpResult:
    status: int
    headers: dict[str, str]
    body: bytes
    duration_s: float

    def json(self) -> dict:
        return json.loads(self.body.decode("utf-8"))


@dataclass
class StreamResult:
    """A streamed chat completion, reassembled from its SSE fragments."""

    content: str = ""
    reasoning_chars: dict[str, int] = field(default_factory=dict)
    tool_calls: list[dict] = field(default_factory=list)
    finish_reason: str | None = None
    usage: dict | None = None
    first_fragment_s: float | None = None
    duration_s: float = 0.0

    def message(self) -> dict:
        message: dict = {"role": "assistant", "content": self.content or None}
        if self.tool_calls:
            message["tool_calls"] = self.tool_calls
        return message


class ApiError(Exception):
    """HTTP status >= 400 returned by Together."""

    def __init__(self, result: HttpResult) -> None:
        super().__init__(f"HTTP {result.status}")
        self.result = result


class StreamError(Exception):
    """The SSE stream was interrupted, malformed or carried an error event."""


class CheckFailed(Exception):
    """The call succeeded but the answer is not what the test expects."""


class Skipped(Exception):
    """The test cannot run (missing argument or prerequisite)."""


def truncate(text: str, limit: int = ERROR_BODY_MAX) -> str:
    return text if len(text) <= limit else text[:limit] + "…"


def error_text(body: bytes) -> str:
    return truncate(body.decode("utf-8", "replace"))


def rate_headers(headers: dict[str, str]) -> dict[str, str]:
    return {name: value for name, value in headers.items()
            if "ratelimit" in name.lower() or "retry" in name.lower()}


def print_http(result: HttpResult) -> None:
    print(f"  HTTP {result.status} en {result.duration_s:.2f} s")
    limits = rate_headers(result.headers)
    if limits:
        print("  Limites : " + ", ".join(f"{name}={value}" for name, value in limits.items()))


def merge_tool_call_deltas(calls: dict[int, dict], deltas: list[dict]) -> None:
    """Merges streamed ``delta.tool_calls`` by ``index``: id, function name, concatenated arguments."""
    for delta in deltas:
        entry = calls.setdefault(delta.get("index", 0), {
            "id": None, "type": "function", "function": {"name": "", "arguments": ""},
        })
        if delta.get("id"):
            entry["id"] = delta["id"]
        function = delta.get("function") or {}
        if function.get("name"):
            entry["function"]["name"] = function["name"]
        entry["function"]["arguments"] += function.get("arguments") or ""


def apply_chunk(result: StreamResult, chunk: dict, calls: dict[int, dict]) -> bool:
    """Adds one SSE chunk to ``result``. True if it carried content, reasoning or a tool call."""
    if chunk.get("error"):
        raise StreamError(f"erreur dans le flux : {truncate(json.dumps(chunk['error'], ensure_ascii=False))}")
    if chunk.get("usage"):
        result.usage = chunk["usage"]
    carried = False
    for choice in chunk.get("choices") or []:
        delta = choice.get("delta") or {}
        if delta.get("content"):
            result.content += delta["content"]
            carried = True
        for name in REASONING_FIELDS:
            if delta.get(name):
                result.reasoning_chars[name] = result.reasoning_chars.get(name, 0) + len(delta[name])
                carried = True
        if delta.get("tool_calls"):
            merge_tool_call_deltas(calls, delta["tool_calls"])
            carried = True
        if choice.get("finish_reason"):
            result.finish_reason = choice["finish_reason"]
    return carried


def read_sse(response, start: float) -> StreamResult:
    """Reads ``data: {...}`` lines until ``data: [DONE]``. StreamError if the stream stops before."""
    result = StreamResult()
    calls: dict[int, dict] = {}
    other_lines: list[str] = []
    done = False
    try:
        for raw in response:
            line = raw.decode("utf-8", "replace").strip()
            if not line or line.startswith(":"):
                continue
            if not line.startswith("data:"):
                other_lines.append(line)
                continue
            data = line[len("data:"):].strip()
            if data == "[DONE]":
                done = True
                break
            try:
                chunk = json.loads(data)
            except json.JSONDecodeError as exc:
                raise StreamError(f"fragment non JSON : {truncate(data)}") from exc
            if apply_chunk(result, chunk, calls) and result.first_fragment_s is None:
                result.first_fragment_s = time.perf_counter() - start
    except (OSError, http.client.HTTPException) as exc:
        raise StreamError(f"flux interrompu : {type(exc).__name__}: {truncate(str(exc))}") from exc
    result.duration_s = time.perf_counter() - start
    result.tool_calls = [calls[index] for index in sorted(calls)]
    if not done:
        received = truncate(" ".join(other_lines)) if other_lines else "rien d'autre"
        raise StreamError(f"flux terminé sans « data: [DONE] » (reçu hors SSE : {received})")
    return result


@dataclass
class Client:
    api_key: str
    calls: list[HttpResult] = field(default_factory=list)
    tts_file: Path | None = None
    tts_file_fr: Path | None = None
    stream_usage: bool = True  # False once Together has refused stream_options

    def _request(self, url: str, body: bytes, content_type: str) -> urllib.request.Request:
        return urllib.request.Request(url, data=body, method="POST", headers={
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": content_type,
            "User-Agent": USER_AGENT,
        })

    def _record(self, result: HttpResult) -> None:
        self.calls.append(result)
        print_http(result)
        if result.status >= 400:
            raise ApiError(result)

    def post(self, url: str, body: bytes, content_type: str) -> HttpResult:
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(self._request(url, body, content_type), timeout=TIMEOUT_S) as response:
                payload = response.read()
                result = HttpResult(response.status, dict(response.headers.items()), payload,
                                    time.perf_counter() - start)
        except urllib.error.HTTPError as exc:
            headers = dict(exc.headers.items()) if exc.headers else {}
            result = HttpResult(exc.code, headers, exc.read(), time.perf_counter() - start)
        self._record(result)
        return result

    def post_json(self, url: str, payload: dict) -> HttpResult:
        return self.post(url, json.dumps(payload).encode(), "application/json")

    def stream_chat(self, payload: dict) -> StreamResult:
        """Streamed chat completion. Retries once without stream_options if Together refuses it."""
        body = dict(payload, stream=True)
        if self.stream_usage:
            body["stream_options"] = {"include_usage": True}
        status, headers = 0, {}
        start = time.perf_counter()
        try:
            request = self._request(CHAT_URL, json.dumps(body).encode(), "application/json")
            with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
                headers = dict(response.headers.items())
                status = response.status
                result = read_sse(response, start)
        except urllib.error.HTTPError as exc:
            error_body = exc.read()
            headers = dict(exc.headers.items()) if exc.headers else {}
            failed = HttpResult(exc.code, headers, error_body, time.perf_counter() - start)
            if self.stream_usage and exc.code == 400 and b"stream_options" in error_body:
                self.calls.append(failed)
                print_http(failed)
                print(f"  stream_options refusé, nouvel essai sans : {error_text(error_body)}")
                self.stream_usage = False
                return self.stream_chat(payload)
            self._record(failed)
            raise  # unreachable: _record raises ApiError for status >= 400
        except StreamError:
            broken = HttpResult(status, headers, b"", time.perf_counter() - start)
            self.calls.append(broken)
            print_http(broken)
            raise
        self._record(HttpResult(status, headers, b"", result.duration_s))
        first = f"{result.first_fragment_s:.2f} s" if result.first_fragment_s is not None else "aucun"
        print(f"  Premier fragment : {first} | total : {result.duration_s:.2f} s")
        return result


def print_reasoning(message: dict | None = None, stream: StreamResult | None = None) -> None:
    """Name and size of the reasoning fields, never their content."""
    sizes = dict(stream.reasoning_chars) if stream else {}
    for name in REASONING_FIELDS:
        if message and message.get(name):
            sizes[name] = len(str(message[name]))
    if not sizes:
        print("  Champ de raisonnement : aucun (ni reasoning ni reasoning_content)")
    for name, size in sizes.items():
        print(f"  Champ de raisonnement : {name} ({size} caractères, non affiché)")


def first_message(result: HttpResult) -> tuple[dict, str | None]:
    """``(message, finish_reason)`` of the first choice of a non-streamed chat completion."""
    data = result.json()
    choices = data.get("choices") or []
    if not choices:
        raise CheckFailed(f"aucun choix dans la réponse : {truncate(json.dumps(data, ensure_ascii=False))}")
    return choices[0].get("message") or {}, choices[0].get("finish_reason")


ChatSender = Callable[["Client", dict], tuple[dict, "str | None"]]


def send_plain(client: Client, payload: dict) -> tuple[dict, str | None]:
    return first_message(client.post_json(CHAT_URL, payload))


def send_stream(client: Client, payload: dict) -> tuple[dict, str | None]:
    result = client.stream_chat(payload)
    if result.reasoning_chars:
        print_reasoning(stream=result)
    return result.message(), result.finish_reason


def simple_payload() -> dict:
    return {"model": CHAT_MODEL, "messages": [{"role": "user", "content": SIMPLE_PROMPT}], "max_tokens": 50}


# --- Tests -------------------------------------------------------------------------------------


def test_chat(client: Client) -> None:
    result = client.stream_chat(simple_payload())
    print(f"  Réponse : {result.content!r} (finish_reason={result.finish_reason})")
    usage = json.dumps(result.usage, ensure_ascii=False) if result.usage else "non envoyé"
    print(f"  usage : {usage}")
    print_reasoning(stream=result)
    if not result.content:
        raise CheckFailed("réponse vide")


def validate_tool_calls(message: dict) -> list[dict]:
    """The ``tool_calls`` of the message, checked: function ``calculer`` with a JSON ``expression``."""
    tool_calls = message.get("tool_calls") or []
    if not tool_calls:
        raise CheckFailed(f"aucun tool_calls renvoyé ; contenu : {truncate(str(message.get('content')))!r}")
    for call in tool_calls:
        function = call.get("function") or {}
        if function.get("name") != "calculer":
            raise CheckFailed(f"outil inattendu : {function.get('name')!r}")
        if not call.get("id"):
            raise CheckFailed("tool_call sans id")
        try:
            arguments = json.loads(function.get("arguments") or "")
        except json.JSONDecodeError as exc:
            raise CheckFailed(f"arguments non JSON : {truncate(str(function.get('arguments')))!r}") from exc
        if not isinstance(arguments, dict) or not isinstance(arguments.get("expression"), str):
            raise CheckFailed(f"argument expression absent ou invalide : {truncate(str(arguments))!r}")
        print(f"  tool_call valide : calculer(expression={arguments['expression']!r})")
    return tool_calls


def function_calling(model: str, send: ChatSender, max_tool_rounds: int = 1) -> Callable[[Client], None]:
    """Tool call, fake result 79.06, final answer. Up to ``max_tool_rounds`` tool-call rounds."""
    def run(client: Client) -> None:
        messages: list[dict] = [{"role": "user", "content": TOOL_PROMPT}]

        def ask() -> tuple[dict, str | None]:
            return send(client, {"model": model, "messages": messages, "tools": [CALCULATOR_TOOL],
                                 "max_tokens": TOOL_MAX_TOKENS})

        message, finish_reason = ask()
        print(f"  Tour 1 : finish_reason={finish_reason}")
        tool_calls = validate_tool_calls(message)
        rounds = 0
        while True:
            rounds += 1
            messages.append({"role": "assistant", "content": message.get("content"), "tool_calls": tool_calls})
            for call in tool_calls:
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": FAKE_TOOL_RESULT})
            message, finish_reason = ask()
            print(f"  Tour {rounds + 1} : finish_reason={finish_reason}")
            if not message.get("tool_calls"):
                break
            if rounds >= max_tool_rounds:
                raise CheckFailed(f"outil encore appelé après {rounds} tour(s) d'appel d'outil "
                                  f"(maximum {max_tool_rounds}), sans réponse finale")
            tool_calls = validate_tool_calls(message)
        print(f"  Tours d'appel d'outil utilisés : {rounds} (maximum {max_tool_rounds})")
        print(f"  Réponse finale : {message.get('content')!r}")
        if not message.get("content"):
            raise CheckFailed("réponse finale vide")
    return run


def image_data_url(image: str) -> str:
    """``data:`` URL of the image, sent as is. CheckFailed if missing or above 4 MB (no resizing)."""
    path = Path(image)
    if not path.is_file():
        raise CheckFailed(f"image introuvable : {image}")
    size = path.stat().st_size
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    print(f"  Image : {path.name} ({size} octets, {mime})")
    if size > IMAGE_MAX_BYTES:
        raise CheckFailed(f"image de {size} octets, au-delà de 4 Mo : la bibliothèque standard ne sait pas "
                          "la redimensionner, fournis une image plus légère")
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def vision(image: str | None) -> Callable[[Client], None]:
    def run(client: Client) -> None:
        if not image:
            raise Skipped("test vision ignoré")
        url = image_data_url(image)
        messages = [{"role": "user", "content": [
            {"type": "text", "text": VISION_PROMPT},
            {"type": "image_url", "image_url": {"url": url}},
        ]}]
        failures: list[str] = []
        for model, send, mode in ((DEEPSEEK_MODEL, send_plain, "non-streaming"),
                                  (CHAT_MODEL, send_stream, "streaming")):
            print(f"  --- {model} ({mode})")
            start = time.perf_counter()
            try:
                message, finish_reason = send(client, {"model": model, "messages": messages,
                                                       "max_tokens": VISION_MAX_TOKENS})
                answer = message.get("content")
                print(f"  Réponse : {answer!r} (finish_reason={finish_reason})")
                if not answer:
                    failures.append(f"{model} : réponse vide")
            except ApiError as exc:
                print(f"  Corps de l'erreur : {error_text(exc.result.body)}")
                failures.append(f"{model} : HTTP {exc.result.status}")
            except (StreamError, CheckFailed) as exc:
                print(f"  Échec : {exc}")
                failures.append(f"{model} : {exc}")
            print(f"  Durée : {time.perf_counter() - start:.2f} s")
        if failures:
            raise CheckFailed(" ; ".join(failures))
    return run


def synthesize(client: Client, text: str, voice: str, prefix: str) -> Path:
    """Calls Kokoro, writes the audio in the system temp directory and returns its path."""
    print(f"  Texte : {len(text)} caractères, voix {voice}")
    result = client.post_json(SPEECH_URL, {
        "model": TTS_MODEL, "input": text, "voice": voice, "response_format": "mp3",
    })
    content_type = result.headers.get("Content-Type", result.headers.get("content-type", ""))
    if "json" in content_type or not result.body:
        raise CheckFailed(f"pas d'audio reçu ({content_type}) : {error_text(result.body)}")
    suffix = ".wav" if "wav" in content_type else ".mp3"
    path = Path(tempfile.gettempdir()) / f"{prefix}_{int(time.time())}{suffix}"
    path.write_bytes(result.body)
    print(f"  Fichier audio : {path} ({path.stat().st_size} octets, {content_type or 'type inconnu'})")
    return path


def test_tts(client: Client) -> None:
    client.tts_file = synthesize(client, TTS_TEXT, TTS_VOICE, "jarvis_tts")


def test_latency(client: Client) -> None:
    failures = 0
    for attempt in range(1, 4):
        print(f"  --- Essai {attempt}")
        try:
            client.stream_chat(simple_payload())
        except ApiError as exc:
            failures += 1
            print(f"  Essai {attempt} en échec : {error_text(exc.result.body)}")
        except StreamError as exc:
            failures += 1
            print(f"  Essai {attempt} en échec : {exc}")
    if failures:
        raise CheckFailed(f"{failures} essai(s) sur 3 en échec")


def build_multipart(fields: dict[str, str], file_name: str, file_bytes: bytes,
                    file_type: str) -> tuple[bytes, str]:
    """``(body, content type)`` of a multipart/form-data request with one file field ``file``."""
    boundary = f"----jarvis{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n'
                     f"{value}\r\n".encode())
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{file_name}"\r\n'
                 f"Content-Type: {file_type}\r\n\r\n".encode() + file_bytes + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def test_stt(client: Client) -> None:
    if client.tts_file_fr is not None and client.tts_file_fr.is_file():
        audio, origin = client.tts_file_fr, f"test 9, voix {TTS_VOICE_FR}"
    elif client.tts_file is not None and client.tts_file.is_file():
        audio, origin = client.tts_file, f"test 6 (repli, le test 9 a échoué), voix {TTS_VOICE}"
    else:
        raise Skipped("transcription ignorée : aucun fichier audio produit par les tests 9 ou 6")
    print(f"  Fichier transcrit : {audio} ({origin})")
    audio_type = "audio/wav" if audio.suffix == ".wav" else "audio/mpeg"
    body, content_type = build_multipart({"model": STT_MODEL, "language": "fr"},
                                         audio.name, audio.read_bytes(), audio_type)
    result = client.post(TRANSCRIPTION_URL, body, content_type)
    text = result.json().get("text")
    print(f"  Texte transcrit (complet) : {text}")
    print(f"  Durée de la transcription : {result.duration_s:.2f} s")
    if not text:
        raise CheckFailed("transcription vide")


def test_tts_french(client: Client) -> None:
    if len(LONG_SENTENCE) <= 200:
        raise CheckFailed(f"la phrase longue ne fait que {len(LONG_SENTENCE)} caractères")
    print(f"  Phrase la plus longue : {len(LONG_SENTENCE)} caractères")
    client.tts_file_fr = synthesize(client, TTS_TEXT_FR, TTS_VOICE_FR, "jarvis_tts_fr")


# --- Runner ------------------------------------------------------------------------------------


@dataclass
class Outcome:
    number: int
    name: str
    result: str
    duration_s: float


def run_test(number: int, name: str, test: Callable[[Client], None], client: Client) -> Outcome:
    print(f"\n=== {number}. {name} ===")
    client.calls.clear()
    start = time.perf_counter()
    try:
        test(client)
        result = "OK"
    except Skipped as exc:
        result = "IGNORÉ"
        print(f"  {exc}")
    except ApiError as exc:
        result = "ÉCHEC"
        print(f"  Corps de l'erreur : {error_text(exc.result.body)}")
    except StreamError as exc:
        result = "ÉCHEC"
        print(f"  Flux en échec : {exc}")
    except CheckFailed as exc:
        result = "ÉCHEC"
        print(f"  Vérification échouée : {exc}")
    except urllib.error.URLError as exc:
        result = "ÉCHEC"
        print(f"  Erreur réseau : {truncate(str(exc.reason))}")
    except Exception as exc:  # noqa: BLE001 - one broken test must not stop the others
        result = "ÉCHEC"
        print(f"  Erreur : {type(exc).__name__}: {truncate(str(exc))}")
    duration = time.perf_counter() - start
    statuses = ", ".join(str(call.status) for call in client.calls) or "-"
    print(f"  -> {result} en {duration:.2f} s (HTTP {statuses})")
    return Outcome(number, name, result, duration)


def print_summary(outcomes: list[Outcome]) -> None:
    rows = sorted(outcomes, key=lambda outcome: outcome.number)
    labels = [f"{outcome.number}. {outcome.name}" for outcome in rows]
    width = max(len(label) for label in labels)
    print("\n=== Récapitulatif ===")
    print(f"  {'Test':<{width}}  {'Résultat':<8}  Durée")
    print(f"  {'-' * width}  {'-' * 8}  {'-' * 8}")
    for label, outcome in zip(labels, rows):
        print(f"  {label:<{width}}  {outcome.result:<8}  {outcome.duration_s:6.2f} s")


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Essai réel des modèles Together AI (JAR-02).")
    parser.add_argument("--image", metavar="CHEMIN", help="image pour le test vision (sinon ignoré)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # « » and accents on a Windows console
    args = parse_args(argv)

    load_dotenv(REPO_ROOT / ".env")
    api_key = os.getenv("TOGETHER_API_KEY")
    if not api_key:
        print("TOGETHER_API_KEY absente (environnement ou fichier .env) : essai impossible.")
        return 2

    client = Client(api_key)
    # Execution order: test 9 before test 8, so that the French audio can be transcribed.
    tests: list[tuple[int, str, Callable[[Client], None]]] = [
        (1, f"Chat simple ({CHAT_MODEL}, streaming)", test_chat),
        (2, f"Function calling ({CHAT_MODEL}, streaming)", function_calling(CHAT_MODEL, send_stream)),
        (3, f"Function calling ({INKLING_MODEL}, jusqu'à 4 tours)",
         function_calling(INKLING_MODEL, send_plain, max_tool_rounds=4)),
        (4, f"Function calling ({DEEPSEEK_MODEL})", function_calling(DEEPSEEK_MODEL, send_plain)),
        (5, f"Vision ({DEEPSEEK_MODEL} + {CHAT_MODEL})", vision(args.image)),
        (6, f"Synthèse vocale ({TTS_MODEL}, {TTS_VOICE})", test_tts),
        (7, f"Latence x3 ({CHAT_MODEL}, streaming)", test_latency),
        (9, f"Voix française ({TTS_MODEL}, {TTS_VOICE_FR})", test_tts_french),
        (8, f"Transcription STT ({STT_MODEL})", test_stt),
        (10, f"Function calling ({DEEPSEEK_MODEL}, streaming)", function_calling(DEEPSEEK_MODEL, send_stream)),
    ]
    outcomes = [run_test(number, name, test, client) for number, name, test in tests]
    print_summary(outcomes)
    return 1 if any(outcome.result == "ÉCHEC" for outcome in outcomes) else 0


if __name__ == "__main__":
    sys.exit(main())

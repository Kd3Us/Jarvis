"""Active specialists: the only place that lists them.

Each specialist lives in ``agents/specialists/<name>.py`` and exposes ``SPEC``
(``{name, description, system_prompt, tools}``). The four current ones are
PROVISIONAL (fake tools, fictitious data): each teammate replaces their file.
"""

from agents.specialists import benchmark, bilan, interne, synthese

ACTIVE_SPECIALISTS: list[dict] = [bilan.SPEC, interne.SPEC, benchmark.SPEC, synthese.SPEC]

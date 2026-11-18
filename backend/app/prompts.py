"""Especificações das seções (módulos das abas Compreensão, Interrelações e Terminologia).

Portadas de LexiCons (lexicons_ref/prompts.ts) e ajustadas para o Deep Research. Os módulos reais vivem em
`prompts_common`, `prompts_dossie`, `prompts_cards` e `prompts_multi`; este arquivo reexporta a API pública
completa para manter compatibilidade integral de imports.
"""
from __future__ import annotations

from .prompts_common import (  # noqa: F401
    CANON_INTRO,
    CANON_SYSTEM,
    CITE_REMINDER,
    CITE_REMINDER_JSON,
    CITE_RULE,
    COMP_ITEMS,
    COVERAGE_RULE,
    THEMATIC_EMPTY,
    THEMATIC_INTRO,
    THEMATIC_WEAK,
    _CITE_GENERAL,
    _LOWER_STARTS,
    _TEXT,
    _bold_line,
    _cap,
    _items,
    _lower,
    _lower_start,
    _norm_word,
    _num,
    _obj,
    _sentence,
    article_from,
    article_of,
    canon_system,
    fix_article,
    focus_line,
    remember_article,
    specialty_line,
    with_bridge,
    with_citations,
    with_context,
)
from .prompts_dossie import dossie_composite, dossie_nuclear  # noqa: F401
from .prompts_cards import (  # noqa: F401
    INTERDISCIPLINARY_MAX,
    JSON_CARDS,
    MODULE_ORDER,
    MODULES,
    SAIRAM_LABELS,
    TRANSLATION_LANGS,
    ModuleSpec,
    _cognatos_md,
    _especialidades_md,
    _traducao_md,
    cognatos_focus,
    legacy_modules,
    module_task,
    module_user,
    task_text,
)
from .prompts_multi import (  # noqa: F401
    FOCO_SCHEMA,
    FOCO_SYSTEM,
    RELACAO_SCHEMA,
    RELACAO_SYSTEM,
    TABELAS_CITE,
    TABELAS_COMPARA_SYSTEM,
    TABELAS_SCHEMA,
    TABELAS_SYSTEM,
    foco_markdown,
    foco_user,
    plan_focus,
    plan_objective,
    relacao_definition,
    relacao_markdown,
    relacao_user,
    tabelas_user,
)

"""Loads config/semantic_layer.yaml: the only views, columns, meanings and reviewed queries the question engine may use."""
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, List

import re

import yaml

from src.config import settings as S


@dataclass(frozen=True)
class VerifiedQuery:
    id: str
    title: str
    sql: str
    triggers: List[str] = field(default_factory=list)
    params: Dict[str, object] = field(default_factory=dict)
    needs: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class Semantic:
    glossary: Dict[str, str]
    views: Dict[str, Dict]                 # name -> {description, columns{name: meaning}}
    queries: Dict[str, VerifiedQuery]

    def schema(self) -> Dict[str, List[str]]:
        return {v: list(d["columns"]) for v, d in self.views.items()}

    def prompt_text(self) -> str:
        out = ["VIEWS (the only tables you may use):"]
        for v, d in self.views.items():
            out.append(f"- {v}: {d['description']}")
            out += [f"    {c}: {m}" for c, m in d["columns"].items()]
        out.append("GLOSSARY:")
        out += [f"- {k}: {m}" for k, m in self.glossary.items()]
        return "\n".join(out)


@lru_cache(maxsize=4)
def _load(path: str) -> Semantic:
    raw = yaml.safe_load(open(path, encoding="utf-8"))
    views = raw.get("views") or {}
    if not views:
        raise ValueError("semantic layer has no views")
    qs = {}
    for q in raw.get("verified_queries") or []:
        qs[q["id"]] = VerifiedQuery(id=q["id"], title=q["title"], sql=re.sub(r"(?<![:\w]):([a-z_]+)\b", r"$\1", " ".join(str(q["sql"]).split())), triggers=[t.lower() for t in q.get("triggers", [])],
                                    params=dict(q.get("params") or {}), needs=list(q.get("needs") or []))
    return Semantic(glossary=dict(raw.get("glossary") or {}), views=views, queries=qs)


def load(path=None) -> Semantic:
    return _load(str(path or S.NL2SQL_SEMANTIC_FILE))

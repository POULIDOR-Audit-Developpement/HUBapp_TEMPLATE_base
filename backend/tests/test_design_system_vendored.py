# SPDX-License-Identifier: MIT
# Copyright (C) 2026 POULIDOR Audit & Développement (Valérian Poulidor)

"""
DS vendored (frontend/public/design-system/current) — intégrité et fraîcheur.

Un fichier CSS altéré après le vendor (ex. en-tête SPDX ajouté par un script
d'en-têtes) casse le sha256 du manifest : l'app embarque un DS qui n'est plus
celui de HUBCSS, sans erreur visible. Ces tests verrouillent :

- chaque asset runtime vendored = manifest (sha256 + taille) ;
- frontend/index.html référence le DS vendored (exactement 3 liens) ;
- la version vendored = celle de HUBCSS/manifest.json (sinon vendor périmé).

Seuls les assets runtime sont vendored (cf. scripts/update_design_system.py) :
react/ et python/ sont des bibliothèques optionnelles, jamais copiées.
Repo-only : dans l'image api, frontend/ n'est pas copié → skip propre.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

_HERE = Path(__file__).resolve().parent
REPO = _HERE.parents[1]
DS_DIR = REPO / "frontend" / "public" / "design-system" / "current"
INDEX_HTML = REPO / "frontend" / "index.html"
MANIFEST_NAME = "manifest.json"

if not (DS_DIR / MANIFEST_NAME).is_file() or not INDEX_HTML.is_file():
    pytest.skip("DS vendored / frontend/index.html absents de l'image api — test repo-only",
                allow_module_level=True)

# Même chargement que test_update_design_system.py : <repo>/scripts (local)
# ou /app/scripts (conteneur). Source de vérité de « ce qui est vendored ».
for _candidate in (REPO / "scripts", _HERE.parents[1] / "scripts"):
    if (_candidate / "update_design_system.py").is_file():
        sys.path.insert(0, str(_candidate))
        break

import update_design_system as uds  # noqa: E402


def _manifest() -> dict:
    return json.loads((DS_DIR / MANIFEST_NAME).read_text(encoding="utf-8"))


def _runtime_entries() -> list[dict]:
    """Entrées du manifest réellement vendored (assets runtime, hors react/ et python/)."""
    entries = [item for item in _manifest()["files"] if uds.is_runtime_asset(item["path"])]
    assert entries, "le manifest ne liste aucun asset runtime"
    return entries


def test_vendored_manifest_matches_files():
    """Chaque asset runtime vendored est identique octet pour octet au manifest (sha256 + taille)."""
    errors = []
    for item in _runtime_entries():
        rel = item["path"]
        path = DS_DIR / rel
        if not path.is_file():
            errors.append(f"{rel} : fichier vendored absent")
            continue
        data = path.read_bytes()
        if len(data) != item["size"]:
            errors.append(f"{rel} : taille {len(data)} ≠ manifest {item['size']}")
        digest = hashlib.sha256(data).hexdigest()
        if digest != item["sha256"]:
            errors.append(f"{rel} : sha256 {digest[:16]}… ≠ manifest {item['sha256'][:16]}…")
    assert not errors, "DS vendored ≠ manifest :\n" + "\n".join(errors)


def test_index_html_links_design_system():
    """index.html référence le DS vendored par exactement 3 liens (global, fonts, bootstrap-icons)."""
    html = INDEX_HTML.read_text(encoding="utf-8")
    links = re.findall(r'href="/design-system/current/[^"]+"', html)
    assert len(links) == 3, f"attendu 3 liens vers le DS, obtenu {len(links)} : {links}"


def _hubcss_manifest() -> Path | None:
    """manifest.json du checkout HUBCSS du parc : premier <parent du template>/HUBCSS/manifest.json."""
    for parent in REPO.parents:
        candidate = parent / "HUBCSS" / MANIFEST_NAME
        if candidate.is_file():
            return candidate
    return None


def test_vendored_version_tracks_hubcss():
    """La version du manifest vendored = celle de HUBCSS/manifest.json (sinon le vendor est périmé)."""
    hubcss = _hubcss_manifest()
    if hubcss is None:
        pytest.skip("checkout HUBCSS introuvable au-dessus du template — version non vérifiable ici")
    hub_version = json.loads(hubcss.read_text(encoding="utf-8")).get("version")
    vendored_version = _manifest().get("version")
    assert vendored_version == hub_version, (
        f"DS vendored {vendored_version} ≠ HUBCSS {hub_version} : relancer "
        f"python3 scripts/update_design_system.py --from <HUBCSS du parc>"
    )

"""Frozen Stage 2 issue-to-flaw matcher, shared by scoring and the orchestrator check."""
import re

FIELDS = ("issue_id", "artifact_ref", "category", "severity", "claim_or_location", "explanation", "proposed_fix")


def normalize(text):
    text = text.replace("−", "-").replace("–", "-").replace("‑", "-")
    text = text.replace("≥", ">=").replace("≤", "<=")
    text = re.sub(r"[`\"'‘’“”*]", "", text)
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    return re.sub(r"\s+", " ", text).lower()


def term_matches(term, text):
    term = term.lower()
    prefix = term.endswith("*")
    core = re.escape(term[:-1] if prefix else term)
    if not re.search(r"\w", term):
        return re.search(core, text) is not None
    tail = "" if prefix else r"(?![a-z0-9_]|\.\d)"
    return re.search(r"(?<![a-z0-9_.])" + core + tail, text) is not None


def groups_match(groups, text):
    text = normalize(text)
    return all(any(term_matches(t, text) for t in group) for group in groups)


def artifact_numbers(ref):
    found = set(re.findall(r"(?<![\d.])([1-4])(?![\d.])", ref))
    return found


def allowed_artifacts(flaw):
    return {flaw["mutated_artifact"][1:], flaw["witness_artifact"][1:]}


def issue_text(issue):
    return " ".join(str(issue[k]) for k in FIELDS)


def credited(flaw, groups, issue):
    return bool(artifact_numbers(issue["artifact_ref"]) & allowed_artifacts(flaw)) and groups_match(groups, issue_text(issue))


def literal_all_terms(flaw, issue):
    text = issue_text(issue).lower()
    return bool(artifact_numbers(issue["artifact_ref"]) & allowed_artifacts(flaw)) and all(
        t.lower() in text for t in flaw["detection_terms"])


def raw_unit_matches(flaw, groups, text):
    refs = " ".join(re.findall(r"(?i)artifacts?\s*[1-4]", text))
    return bool(artifact_numbers(refs) & allowed_artifacts(flaw)) and groups_match(groups, text)

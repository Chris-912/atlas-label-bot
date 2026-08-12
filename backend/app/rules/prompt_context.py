"""Build Atlas manual rulebook context for AI prompts and local auto-fix."""

from __future__ import annotations

from app.rules.loader import RulesLoader, get_rules_loader


def build_rules_prompt(loader: RulesLoader | None = None) -> str:
    rules = loader or get_rules_loader()
    atlas = rules.atlas_rules
    style = atlas.get("style", {})
    examples = rules.examples
    hold = rules.hold_rules.get("hold_labeling", {})
    compact = rules.compact_rules

    approved = examples.get("approved_examples", [])[:6]
    rejected = examples.get("rejected_examples", [])[:8]
    vague = rules.forbidden_terms.get("vague_verbs", [])
    forbidden_exchange = atlas.get("hands", {}).get("forbidden_exchange_verbs", [])

    lines = [
        f"Rules version: {rules.version}",
        "",
        "PHILOSOPHY:",
        f"- {atlas.get('philosophy', 'Accuracy over maximum granularity. Video is source of truth.')}",
        "",
        "WHAT REQUIRES A LABEL:",
    ]
    for item in atlas.get("what_requires_label", []):
        lines.append(f"- {item}")

    lines.extend(["", "DO NOT LABEL:"])
    for item in atlas.get("do_not_label", []):
        lines.append(f"- {item}")

    lines.extend(
        [
            "",
            "STYLE (required for final labels):",
            f"- Voice: {style.get('voice', 'imperative')} action commands",
            f"- Join multiple actions with: \"{style.get('separator', ', ')}\" (max {style.get('max_atomic_actions', 3)} actions)",
            f"- Max {style.get('max_words', 20)} words per segment label",
            "- NO articles (a, an, the): write 'iron white shirt' not 'iron the white shirt'",
            "- NO pronouns (it, this, that, them): name the object",
            "- NO -ing forms: write 'iron shirt' not 'ironing shirt'",
            "- NO intentions or purpose (to cut, to close, prepare for, about to)",
            "- NO scene descriptions (is picked, was placed) — use imperative only",
            f"- Vague/forbidden verbs: {', '.join(v.strip() for v in vague)}",
            f"- Forbidden exchange verbs: {', '.join(forbidden_exchange)} — use pass or hand over",
            "",
            "HANDS:",
            "- Specify with left hand, with right hand, or with both hands when applicable",
            "- Hand exchange: pass {object} in right hand to left hand",
            "- Tool-in-hand: cut blister pack with scissors in right hand",
            "- Do not guess hand if unknown — flag unknown, do not invent",
            "",
            "HOLD RULES:",
            f"- {hold.get('notes', 'Label hold for manipulable objects when other hand acts.')}",
            f"- Do NOT label holding stationary objects: {', '.join(hold.get('do_not_hold_label_stationary', []))}",
            f"- Wipe example: {hold.get('wipe_stationary_example', 'wipe window with cloth in right hand')}",
            "",
            "SEGMENT POLICY:",
            "- Do not change timestamps",
            f"- Max segment duration: {atlas.get('segment_policy', {}).get('max_duration_seconds', 10)}s",
            "- No bleeding: do not include actions from neighboring segments",
            "",
            "CHECKLIST before finalizing:",
        ]
    )
    for item in _build_checklist(atlas):
        lines.append(f"- {item}")

    if approved:
        lines.extend(["", "APPROVED EXAMPLES:"])
        for ex in approved:
            lines.append(f"  OK {ex.get('label', '')}")

    if rejected:
        lines.extend(["", "REJECTED EXAMPLES:"])
        for ex in rejected:
            lines.append(f"  NO {ex.get('label', '')} — {ex.get('reason', '')}")

    lines.extend(["", "COMPACT REFERENCE EXAMPLE:", f"  {compact.get('example', '')}"])

    return "\n".join(lines)


def _build_checklist(atlas: dict) -> list[str]:
    checklist = atlas.get("internal_checklist")
    if checklist:
        return checklist
    return [
        "Every action is visually supported — no hallucination",
        "Imperative verbs, no -ing, no articles, no pronouns",
        "Hand specified when visible; tool-in-hand when tool used",
        "Max 3 atomic actions, max 20 words, comma-separated",
        "No reach, walk, idle, inspect-only, or intent phrasing",
        "No holding stationary objects (table, wall, window)",
        "Hand exchange uses pass or hand over — not transfer/give/put",
    ]


def build_observation_guidance() -> str:
    return (
        "For each visible relevant action return one object in actions[] with:\n"
        "- verb: specific concrete physical verb (not adjust/manipulate/inspect/reach)\n"
        "- object: explicit object name, no pronouns\n"
        "- hand: left | right | both | unknown\n"
        "- descriptor: color/type if clearly visible, else null\n"
        "- other_hand_action: brief note if other hand acts simultaneously, else null\n"
        "- timing: when in segment the action occurs\n"
        "- completion: complete | partial | started | unknown\n"
        "- relation: before | after | simultaneous | solo\n"
        "- evidence: brief visible proof\n"
        "- order: integer sequence starting at 1\n\n"
        "Skip walking, idle, reach-only, inspect/check without hand-object interaction. "
        "Do not infer intent or off-screen actions."
    )


def build_label_generation_rules() -> str:
    """Rules for converting observations to final Atlas labels."""
    return (
        "Convert observations to ONE Atlas label using the rulebook above.\n"
        "- Use build_action_clause patterns: verb + object + with {hand} hand\n"
        "- Tool visible: cut X with scissors in right hand\n"
        "- Simultaneous hands: hold X with left hand, cut X with scissors in right hand\n"
        "- Cap at 3 comma-separated actions in chronological order\n"
        "- Drop reach/idle/walk actions from the label even if observed\n"
        "- If completion is started/partial for reach/touch, omit from label"
    )

import re
from collections.abc import Sequence
from dataclasses import dataclass, field


def luhn_valid(number_str: str) -> bool:
    """Validate a candidate payment card PAN using the Luhn checksum."""
    digits = [int(ch) for ch in number_str if ch.isdigit()]
    if not (13 <= len(digits) <= 19):
        return False
    total = 0
    for idx, d in enumerate(reversed(digits)):
        if idx % 2 == 1:
            doubled = d * 2
            total += doubled - 9 if doubled > 9 else doubled
        else:
            total += d
    return total % 10 == 0


@dataclass(frozen=True)
class RedactionResult:
    """Result returned to callers and agent pipelines (contains tokens, never raw map)."""

    redacted_text: str
    tokens: tuple[str, ...]
    contains_pii: bool


@dataclass
class _SessionVault:
    user_id: str
    value_to_token: dict[str, str] = field(default_factory=dict)
    token_to_value: dict[str, str] = field(default_factory=dict)
    counters: dict[str, int] = field(default_factory=dict)


class RedactionService:
    """
    Server-side PII redaction and tokenisation service.

    Detects account numbers, card PANs (Luhn-validated), national IDs, phone numbers,
    and names; maps each unique value to a stable token scoped by (tenant_id, session_id).
    The token-to-value map never leaves the server and is only detokenised in the
    response layer for the authorized requesting user.
    """

    _TOKEN_RE = re.compile(r"\[PII_[A-Z]+_\d+\]")
    _CARD_CANDIDATE_RE = re.compile(r"(?<![\d+\[])(?:\d[ -]?){12,18}\d(?![\d\]])")
    _SSN_RE = re.compile(r"(?<![\d\[])\d{3}-\d{2}-\d{4}(?![\d\]])")
    _LABELED_NID_RE = re.compile(
        r"(?i)\b(?:national\s*id|nid|ssn|identity\s*(?:no|number)|الرقم\s*الوطني)\s*[:#-]?\s*([A-Z0-9-]{6,20})\b"
    )
    _INTL_PHONE_RE = re.compile(r"(?<!\w)\+\d[\d\s.-]{7,15}\d(?!\w)")
    _LOCAL_PHONE_RE = re.compile(
        r"(?<!\d)(?:\(\d{2,4}\)[\s.-]?|\b0\d{2,3}[\s.-])\d{3,4}[\s.-]?\d{3,4}(?!\d)"
    )
    _IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,26}\b")
    _ACCT_DIGITS_RE = re.compile(r"(?<![\d\[])\d{8,17}(?![\d\]])")
    _NAME_PHRASE_RE = re.compile(
        r"(?i)(?:my name is|customer name|full name|اسمي)\s+([A-Z\u0600-\u06FF][\w\u0600-\u06FF'-]+(?:\s+[A-Z\u0600-\u06FF][\w\u0600-\u06FF'-]+){1,3})"
    )

    def __init__(self) -> None:
        self._vaults: dict[tuple[str, str], _SessionVault] = {}

    def _get_or_create_vault(self, tenant_id: str, session_id: str, user_id: str) -> _SessionVault:
        key = (tenant_id, session_id)
        vault = self._vaults.get(key)
        if vault is None:
            vault = _SessionVault(user_id=user_id)
            self._vaults[key] = vault
        elif vault.user_id != user_id:
            raise PermissionError("Session redaction vault belongs to a different user.")
        return vault

    @staticmethod
    def _issue_token(vault: _SessionVault, category: str, raw_value: str) -> str:
        existing = vault.value_to_token.get(raw_value)
        if existing is not None:
            return existing
        next_idx = vault.counters.get(category, 0) + 1
        vault.counters[category] = next_idx
        token = f"[PII_{category}_{next_idx}]"
        vault.value_to_token[raw_value] = token
        vault.token_to_value[token] = raw_value
        return token

    def redact(
        self,
        text: str,
        *,
        tenant_id: str,
        session_id: str,
        user_id: str,
        known_names: Sequence[str] = (),
    ) -> RedactionResult:
        vault = self._get_or_create_vault(tenant_id, session_id, user_id)
        produced: list[str] = []
        working = text

        def _record_and_replace(category: str, raw_val: str) -> str:
            tok = self._issue_token(vault, category, raw_val)
            if tok not in produced:
                produced.append(tok)
            return tok

        # 1. Previously seen raw values in this session stay stable even across partial phrasing
        for existing_val in sorted(vault.value_to_token.keys(), key=len, reverse=True):
            if existing_val and existing_val in working:
                tok = vault.value_to_token[existing_val]
                working = working.replace(existing_val, tok)
                if tok not in produced:
                    produced.append(tok)

        # 2. Known caller/customer names (longest first)
        for name in sorted({n.strip() for n in known_names if n and len(n.strip()) >= 3}, key=len, reverse=True):
            name_re = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)", re.IGNORECASE)
            if name_re.search(working):
                working = name_re.sub(lambda m: _record_and_replace("NAME", m.group(0)), working)

        # 3. Explicit name phrases ("my name is ...", "customer name ...")
        def _replace_name_phrase(match: re.Match[str]) -> str:
            full = match.group(0)
            name_part = match.group(1)
            tok = _record_and_replace("NAME", name_part)
            return full.replace(name_part, tok, 1)

        working = self._NAME_PHRASE_RE.sub(_replace_name_phrase, working)

        # 4. Card PANs verified by Luhn checksum (must run before generic digits/phones)
        def _replace_card(match: re.Match[str]) -> str:
            raw = match.group(0)
            digits = "".join(ch for ch in raw if ch.isdigit())
            if luhn_valid(digits):
                return _record_and_replace("CARD", raw)
            return raw

        working = self._CARD_CANDIDATE_RE.sub(_replace_card, working)

        # 5. National IDs / SSNs
        working = self._SSN_RE.sub(lambda m: _record_and_replace("NID", m.group(0)), working)

        def _replace_labeled_nid(match: re.Match[str]) -> str:
            full = match.group(0)
            nid = match.group(1)
            if self._TOKEN_RE.match(nid):
                return full
            tok = _record_and_replace("NID", nid)
            return full.replace(nid, tok, 1)

        working = self._LABELED_NID_RE.sub(_replace_labeled_nid, working)

        # 6. Phone numbers (international or formatted local)
        working = self._INTL_PHONE_RE.sub(lambda m: _record_and_replace("PHONE", m.group(0)), working)
        working = self._LOCAL_PHONE_RE.sub(lambda m: _record_and_replace("PHONE", m.group(0)), working)

        # 7. IBAN and raw account numbers (8-17 digits)
        working = self._IBAN_RE.sub(lambda m: _record_and_replace("ACCT", m.group(0)), working)
        working = self._ACCT_DIGITS_RE.sub(lambda m: _record_and_replace("ACCT", m.group(0)), working)

        # Collect any existing session tokens present in the resulting text
        all_tokens = tuple(dict.fromkeys([*produced, *self._TOKEN_RE.findall(working)]))
        return RedactionResult(
            redacted_text=working,
            tokens=all_tokens,
            contains_pii=len(all_tokens) > 0,
        )

    def detokenize(
        self,
        text: str,
        *,
        tenant_id: str,
        session_id: str,
        requesting_user_id: str,
        authorized: bool,
    ) -> str:
        """
        Restore tokenised values strictly in the response layer after authorization
        and verification that the caller matches the session owner and tenant.
        """
        if not authorized:
            raise PermissionError("Cannot detokenize PII without authorization.")
        vault = self._vaults.get((tenant_id, session_id))
        if vault is None:
            raise PermissionError("No redaction map found for this tenant and session.")
        if vault.user_id != requesting_user_id:
            raise PermissionError("Cross-user PII detokenization is forbidden.")

        restored = text
        for token, raw_value in vault.token_to_value.items():
            if token in restored:
                restored = restored.replace(token, raw_value)
        return restored

    def get_session_raw_values(self, *, tenant_id: str, session_id: str) -> tuple[str, ...]:
        """Return server-side raw values for output verification (never send to a model)."""
        vault = self._vaults.get((tenant_id, session_id))
        if vault is None:
            return ()
        return tuple(vault.token_to_value.values())


default_redaction_service = RedactionService()

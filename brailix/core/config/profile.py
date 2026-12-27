"""The :class:`BrailleProfile` dataclass.

This module holds nothing but the data type and its lookup methods.
The actual loading machinery lives in :mod:`brailix.core.config.loader`,
which constructs and returns ``BrailleProfile`` instances.

It names **no** braille standard. That is the point of the type: every
language and every standard is compiled through this one profile, so a field
(or an import) that knows about one of them makes the shared model a place
each new standard has to be added to. The per-language slots
(:attr:`~BrailleProfile.lang_tables` for cells,
:attr:`~BrailleProfile.lang_specs` for everything else) are what a standard's
own data arrives through instead, and its own backend is what interprets it.
"""

from __future__ import annotations

from collections.abc import Mapping as _Mapping
from dataclasses import dataclass as _dataclass
from dataclasses import field as _field
from dataclasses import replace as _replace
from typing import Any as _Any

from brailix.core.config._helpers import (
    _feature_lookup,
    _feature_merge,
)

# Runtime import, not TYPE_CHECKING: ``with_features`` is public API and
# ``tests/test_public_api.py`` resolves its annotations at runtime — an
# import that only exists for the type checker breaks
# ``typing.get_type_hints`` on a public object (the same trap
# ``brailix/pipeline/_pipeline.py`` documents for its own imports).
from brailix.core.errors import WarningCollector


@_dataclass(slots=True)
class BrailleProfile:
    """Resolved profile: all table files are read and parsed."""

    name: str
    # Required: every profile declares its own language subtag in JSON
    # (e.g. ``zh-CN`` / ``ja-JP``). There is no built-in default language;
    # the loader raises if a profile omits it.
    language: str
    cell: str = "six_dot"
    features: dict[str, _Any] = _field(default_factory=dict)

    # Punctuation values are *cell sequences* — one entry may map to
    # several cells (e.g. the Chinese full stop 。 = ⠐⠆ is two cells). Same shape as
    # ``math_symbols`` so the backend treats them uniformly.
    punctuation: dict[str, tuple[tuple[int, ...], ...]] = _field(default_factory=dict)
    punctuation_spacing: dict[str, tuple[bool, bool]] = _field(default_factory=dict)
    digits: dict[str, tuple[int, ...]] = _field(default_factory=dict)
    number_sign: tuple[int, ...] = ()
    decimal_point: tuple[int, ...] = ()
    thousands_sep: tuple[int, ...] = ()
    # connector (⠤): the cell the backend renders for a :class:`Connector` —
    # the joiner inside a letter+hanzi compound word (x轴 / T恤). Single
    # cell; empty () when a profile doesn't declare one (the Connector
    # then degrades to a blank cell). Both shipped zh profiles set ⠤
    # (dots 3-6) via ``tables.connector``.
    connector: tuple[int, ...] = ()
    # The letter+hanzi compound lexicon used to be a ``zh_compounds`` field
    # right here — scheme-neutral zh data welded onto the shared profile
    # type, where the next language's equivalent would have needed a
    # ``ja_compounds`` beside it. It now rides the generic per-language
    # slot: ``lang_specs["zh"]["compounds"]`` (read via
    # :meth:`lang_spec`), exactly where ``ncb_exceptions`` lives.
    math_symbols: dict[str, tuple[tuple[int, ...], ...]] = _field(default_factory=dict)
    math_functions: dict[str, tuple[tuple[int, ...], ...]] = _field(default_factory=dict)
    # Math structures keyed by dotted names (``fraction.bar`` etc.).
    math_structures: dict[str, tuple[tuple[int, ...], ...]] = _field(default_factory=dict)
    # Antoine "lower" digit cells, used for atomic digit/digit fractions.
    math_digits_lower: dict[str, tuple[int, ...]] = _field(default_factory=dict)
    # per-symbol (space_before, space_after) flags; missing entries default to (False, False).
    math_symbol_spacing: dict[str, tuple[bool, bool]] = _field(default_factory=dict)
    # per-symbol exact (space_before_count, space_after_count) blank counts
    # (e.g. (1, 2) for ∵ / ∴ per GB/T 18028-2010 6.8.2.1).
    math_symbol_spacing_counts: dict[str, tuple[int, int]] = _field(default_factory=dict)
    # Per-symbol role: one of "op"/"rel"/"delim"/"punct"/"shape"/"big_op"/"accent".
    # Lookup defaults to ``None``.
    math_symbol_roles: dict[str, str] = _field(default_factory=dict)
    # Contextual accent-mark kind for chars that render as a vector mark
    # (over-arrow / short bar) when they sit in an accent over/under position:
    # → / ← (\vec, \overrightarrow, \overleftarrow) -> "arrow"; ¯ / ― / ‾
    # (\bar, \overline) -> "bar". Independent of the global role — → stays
    # role=rel for ordinary relation use. The cells come from
    # ``math_structures`` (accent.mark.<kind>.{single,double}); this map
    # only names the kind, so the backend can pick single vs double by the
    # base letter count.
    math_symbol_accent_marks: dict[str, str] = _field(default_factory=dict)
    # Symbols that take the 46-dot script prefix when subscripted/superscripted
    # (e.g. ∫ and ∮ per cn_current).
    math_symbol_script_prefix_flags: dict[str, bool] = _field(default_factory=dict)
    # Symbols that take a category marker (``structures.indicator.<name>``)
    # in front of their cells: maps the symbol char → the marker name
    # ("symbol" ⠫ / "operation" ⠰ / "negation" ⠈). The backend emits the
    # marker, so these symbols' cells stay bare — the same pathway a
    # function name uses, instead of baking the marker into the table.
    math_symbol_indicator_flags: dict[str, str] = _field(default_factory=dict)
    # Function flags: which functions behave as big-ops, which take the
    # 46-dot script prefix.
    math_function_big_op_flags: dict[str, bool] = _field(default_factory=dict)
    math_function_script_prefix_flags: dict[str, bool] = _field(default_factory=dict)
    # Neutral letter tables (no context prefix). Shared between the math
    # backend (which prepends a script-class prefix from math.structures)
    # and the future LatinBraille backend (which applies its own rules).
    # Two sub-keys: "lower" and "upper", each maps char → dot tuple.
    latin_letters: dict[str, dict[str, tuple[int, ...]]] = _field(default_factory=dict)
    greek_letters: dict[str, dict[str, tuple[int, ...]]] = _field(default_factory=dict)
    # Music (BANA 2015 Music Braille Code) — nested by topic:
    # ``music["notes"]["whole_or_16th_C"]`` -> ``((1,3,4,5,6),)``.
    # An empty cell (BANA prints two cell groups with an internal space)
    # is stored as ``()`` inside the cell sequence — e.g. a 4-cell entry
    # whose third cell is empty becomes ``((1,4),(1,4),(),(1,4))``.
    # Subdirectories (instruments/, vocal/) are flattened with a single-
    # level prefix in the topic key: ``music["instruments.keyboard"]``,
    # ``music["vocal.music_lines"]``, ...
    music: dict[str, dict[str, tuple[tuple[int, ...], ...]]] = _field(default_factory=dict)
    # Declarative, non-cells rule sections per music topic (e.g.
    # ``chord_symbols`` -> ``kind_spec`` -> chord-kind emit recipes),
    # loaded from ``_``-prefixed sections the cells loader skips.
    music_specs: dict[str, dict[str, _Any]] = _field(default_factory=dict)
    # English IPA phonetic table: IPA phoneme string -> cell sequence
    # (``"tʃ" -> ((2,3,4,5),(1,5,6))``). Multi-character phonemes
    # (diphthongs eɪ / affricates tʃ / long vowels iː) are stored whole;
    # the phonetic backend matches greedily longest-first so a 2-char
    # phoneme wins over its 1-char prefix. Empty when a profile declares
    # no ``tables.phonetic``.
    phonetic: dict[str, tuple[tuple[int, ...], ...]] = _field(default_factory=dict)
    # Per-language braille tables (ARCHITECTURE#arch-language-slots generic language
    # slot): subtag -> table name -> entry -> cell sequence, e.g.
    # ``lang_tables["ja"]["kana"]["カ"] == ((1, 6),)``. New languages put
    # their cell tables here (read via :meth:`lang_table`) instead of
    # welding per-language fields onto this dataclass. Chinese reads its
    # phoneme tables the same way (``lang_table("initials")`` and friends);
    # they used to be three fields on this class, which is what made adding
    # a language mean editing a shared dataclass.
    lang_tables: dict[
        str, dict[str, dict[str, tuple[tuple[int, ...], ...]]]
    ] = _field(default_factory=dict)
    # The same generic slot for a language's **non-cell** rules: subtag ->
    # spec name -> whatever that language's backend loaded, e.g.
    # ``lang_specs["zh"]["ncb_exceptions"]`` (the tone-omission,
    # character-override and word-override records of GF0019-2018, loaded from
    # one ``tables.zh.exceptions`` resource; a profile that doesn't declare it
    # simply has no entry and the NCB call sites all no-op).
    #
    # Read via :meth:`lang_spec`. The value is deliberately ``Any``: this class
    # is the profile type EVERY language plugs into, so it must not know what
    # any one standard's rules look like. ``zh_exceptions: NcbExceptions``
    # used to be a field right here — a shared model naming one concrete
    # Chinese standard, and importing its type, while the comment above said
    # new languages arrive through the generic slot rather than by growing
    # this dataclass. The next standard would have added ``ja_exceptions``
    # beside it, and the one after that ``ko_exceptions``. What the type
    # actually is stays the owning backend's business: the Chinese backend
    # knows it reads an ``NcbExceptions``, and nothing between here and there
    # has to.
    #
    # Distinct from :attr:`music_specs`, which is the same idea scoped to a
    # music topic rather than to a language.
    lang_specs: dict[str, dict[str, _Any]] = _field(default_factory=dict)
    # Per-instance lazy cache for letter() results. Excluded from
    # ``__eq__`` / ``__repr__``: it's runtime-populated memoization, so two
    # profiles built from identical tables must stay equal (and hashable as
    # config-cache keys) even after one has had ``letter()`` called on it.
    _letter_cache: dict[str, tuple[tuple[int, ...], ...] | None] = _field(
        default_factory=dict, compare=False, repr=False
    )

    # -- Features -----------------------------------------------------

    def feature(self, key: str, default: _Any = None) -> _Any:
        """Look up a feature by its dotted name (``"math.simplify_fraction"``,
        ``"zh.tone"``), returning ``default`` when it isn't set.

        The key is the path, whole: the group a flag lives in is part of what
        it is called, and it is the same string :meth:`with_features` and the
        ``profile_features`` pipeline field write by. A flag declared at the
        top level of the features table (a plugin's own switch, say) is
        addressed by its bare name, which is that same rule with one segment.

        Live changes to ``self.features`` are honoured — the dict is re-walked
        on every call rather than the lookup being cached at load time.
        """
        sentinel = object()
        value = _feature_lookup(self.features, key, sentinel)
        return default if value is sentinel else value

    def with_features(
        self,
        overrides: _Mapping[str, _Any],
        *,
        warnings: WarningCollector | None = None,
    ) -> BrailleProfile:
        """A copy of this profile with ``overrides`` written into its features.

        Keys are the same dotted paths :meth:`feature` reads
        (``"zh.tone"``), so a caller overrides a flag by the name the
        profile documents it under. Everything else — every table, the
        language, the name — is carried across unchanged: this is the
        *same standard with one flag set differently*, not a different
        profile.

        A **copy**, never an in-place edit. The features dict is part of
        what :func:`~brailix.pipeline._fingerprint.profile_digest` hashes,
        so a pipeline that has already computed its fingerprint from this
        profile must not see the value move underneath it; and a caller
        who loaded the profile for their own use keeps what they loaded.

        An override whose value the flag's type table rejects — a bool flag
        handed the string ``"false"`` — is dropped with a
        ``CONFIG_FEATURE_BAD_VALUE`` warning; an override under a key no
        reader knows is written but warned (``CONFIG_FEATURE_UNKNOWN_KEY``,
        the typo hint — the features table stays an open extension point).
        Both are reported on ``warnings`` when a
        :class:`~brailix.core.errors.WarningCollector` is supplied (the
        ``profile_features`` pipeline path always supplies one, so the
        diagnostics ride the pipeline's compile results); see
        :func:`~brailix.core.config._helpers._feature_merge`.

        Returns ``self`` unchanged when ``overrides`` is empty — the
        common case, and one that should cost nothing.

        This is the narrow, in-memory sibling of dropping a same-named
        profile JSON on ``extra_profile_paths``: that replaces the whole
        file, this changes named flags and nothing else.
        """
        if not overrides:
            return self
        return _replace(
            self,
            features=_feature_merge(
                self.features, overrides, warnings=warnings
            ),
            # A fresh memo rather than the original's. ``letter()`` results
            # depend on the letter / structure tables, not on features, so
            # sharing would be harmless today — but it would be a mutable
            # object owned by two profiles, which is a fact nobody reading
            # either one would expect.
            _letter_cache={},
        )

    # -- Per-language tables (ARCHITECTURE#arch-language-slots) -------

    def lang_table(self, name: str) -> dict[str, tuple[tuple[int, ...], ...]]:
        """Per-language cell table ``name`` (e.g. ``"kana"``) for this
        profile's language subtag, or ``{}`` if absent.

        Every language reads its cell tables this way — Japanese
        ``lang_table("kana")``, Chinese ``lang_table("finals")`` — so a new
        language ships tables without this dataclass growing a field. Keyed
        by the subtag before the hyphen in :attr:`language`
        (``ja-JP`` -> ``ja``)."""
        lang = self.language.split("-")[0]
        return self.lang_tables.get(lang, {}).get(name, {})

    def lang_spec(self, name: str, default: _Any = None) -> _Any:
        """Per-language **non-cell** rule record ``name``, or ``default``.

        :meth:`lang_table`'s counterpart for the rules that are not a
        char-to-cells mapping — the Chinese backend's
        ``lang_spec("ncb_exceptions")``. Keyed by the same language subtag, so
        a profile for another standard simply has no entry and its backend's
        call sites no-op on the default.

        Untyped by design: what the record *is* belongs to the backend that
        loaded it and reads it, not to the profile type every language shares
        (see :attr:`lang_specs`).
        """
        lang = self.language.split("-")[0]
        return self.lang_specs.get(lang, {}).get(name, default)

    # -- Math symbol lookups -----------------------------------------

    def math_symbol(self, ch: str) -> tuple[tuple[int, ...], ...] | None:
        return self.math_symbols.get(ch)

    def math_symbol_spaces(self, ch: str) -> tuple[bool, bool]:
        """Return (space_before, space_after) flags for a math symbol.
        Missing/unknown symbols default to (False, False)."""
        return self.math_symbol_spacing.get(ch, (False, False))

    def math_symbol_space_counts(self, ch: str) -> tuple[int, int]:
        """Return exact (space_before_count, space_after_count) blank-cell
        counts for a math symbol. Falls back to ``math_symbol_spacing``
        (bool → 0/1) when no explicit count is recorded."""
        counts = self.math_symbol_spacing_counts.get(ch)
        if counts is not None:
            return counts
        before, after = self.math_symbol_spacing.get(ch, (False, False))
        return (int(before), int(after))

    def math_symbol_role(self, ch: str) -> str | None:
        """Return the role of a math symbol — one of ``"op"``, ``"rel"``,
        ``"delim"``, ``"punct"``, ``"shape"``, ``"big_op"``, ``"accent"``,
        or ``None`` if the character isn't in the symbols table."""
        return self.math_symbol_roles.get(ch)

    def math_accent_mark_kind(self, ch: str) -> str | None:
        """Accent-mark kind for ``ch`` (``"arrow"`` / ``"bar"``), or
        ``None`` if the char carries no ``accent_mark`` tag.

        Non-``None`` means: when ``ch`` is an over/under accent, render it
        as a vector mark via ``accent.mark.<kind>.{single,double}`` instead
        of its ordinary symbol cells. This is what lets → / ← double as the
        vector arrow mark in accent context while staying role=rel everywhere
        else."""
        return self.math_symbol_accent_marks.get(ch)

    def math_symbol_script_prefix(self, ch: str) -> bool:
        """Whether this symbol takes a 46-dot prefix in front of its
        sub/superscript indicator. True for ∫ ∮ in cn_current."""
        return self.math_symbol_script_prefix_flags.get(ch, False)

    def math_symbol_indicator(self, ch: str) -> str | None:
        """The category-marker name this symbol takes in front of its
        cells, or ``None``. The backend prefixes ``structures.indicator.
        <name>`` — ``"symbol"`` ⠫ (quantifiers ∀∃∇ + shapes), ``"operation"``
        ⠰ (set/logic ∪∩∧∨∖), ``"negation"`` ⠈ (≠≯≮ …). Keeping it a backend
        step means the symbol table never bakes the marker into cells."""
        return self.math_symbol_indicator_flags.get(ch)

    def punctuation_spaces(self, ch: str) -> tuple[bool, bool]:
        """Return (space_before, space_after) flags for a punctuation char.
        Missing/unknown chars default to (False, False)."""
        return self.punctuation_spacing.get(ch, (False, False))

    # -- List markers ---------------------------------------------------
    #
    # Block-level list expansion (``backend.block._expand_list``) used
    # to query the punct table by literal characters ``"·"`` / ``"."``,
    # baking the marker choice into the backend. These accessors move
    # that choice into the profile: the default values match BANA /
    # Current Chinese Braille conventions, and a profile JSON can override either via
    # ``features.list.unordered_marker`` / ``features.list.ordered_marker``
    # — the actual cells still come from the punct table, so a profile
    # that wants ``"-"`` for unordered just needs to ensure ``"-"`` is
    # mapped in ``punct.json``.

    def list_marker_unordered_char(self) -> str:
        """Character used as the unordered-list bullet (BANA: ``·``)."""
        return self.feature("list.unordered_marker", "·")

    def list_marker_ordered_char(self) -> str:
        """Character placed after the digit in ordered lists (``.``)."""
        return self.feature("list.ordered_marker", ".")

    # -- Letter with script-class prefix --------------------------------
    #
    # This API is **not math-specific**. Math identifiers use it, but
    # so do quantity units (``kg``, ``cm``) in the number backend and
    # potentially any future backend that needs to render a single
    # Latin/Greek letter with the profile's context prefix attached.

    def letter(self, ch: str) -> tuple[tuple[int, ...], ...] | None:
        """Look up a single Latin/Greek letter with its script-class
        prefix prepended.

        Reads ``latin_letters`` / ``greek_letters`` for the bare letter
        cell, then prepends the matching ``letter_prefix.{script}_{case}``
        cell from ``math_structures``. Result is cached per character.
        Returns ``None`` when the character isn't in any letter table —
        caller decides on the fallback.
        """
        if ch in self._letter_cache:
            return self._letter_cache[ch]
        result = self._compose_letter(ch)
        self._letter_cache[ch] = result
        return result

    def bare_letter(self, ch: str) -> tuple[int, ...] | None:
        """Look up the bare letter cell for ``ch`` — **without** the
        script-class prefix.

        Used by callers that emit the prefix themselves (or skip it
        entirely): the Latin backend emits the prefix only on the first
        letter of a word and uses ``bare_letter`` for every subsequent
        character. Reads the same ``latin_letters`` / ``greek_letters``
        tables as :meth:`letter`. Returns ``None`` when the character
        isn't in any letter table.
        """
        for _key, letters in self._letter_buckets():
            cells = letters.get(ch)
            if cells is not None:
                return cells
        return None

    def letter_class(self, ch: str) -> str | None:
        """Return the script-class bucket key for a letter character —
        ``"latin_lower"`` / ``"latin_upper"`` / ``"greek_lower"`` /
        ``"greek_upper"`` — or ``None`` when the character isn't in any
        letter table.

        This is the key the letter-sign rule
        partitions on: consecutive letters of the same class share one
        ``letter_prefix.{class}`` sign. (Within a MATH identifier run a
        class change starts a new sign; the Latin word path instead signs
        once per word — see ``backend/latin.py`` for that trade-off.)
        """
        for key, letters in self._letter_buckets():
            if ch in letters:
                return key
        return None

    def _letter_buckets(
        self,
    ) -> tuple[tuple[str, dict[str, tuple[int, ...]]], ...]:
        """The four (script, case) letter tables, keyed by the
        ``letter_prefix.*`` class name each maps to."""
        return (
            ("latin_lower", self.latin_letters.get("lower", {})),
            ("latin_upper", self.latin_letters.get("upper", {})),
            ("greek_lower", self.greek_letters.get("lower", {})),
            ("greek_upper", self.greek_letters.get("upper", {})),
        )

    def _compose_letter(
        self, ch: str
    ) -> tuple[tuple[int, ...], ...] | None:
        """Build the cell sequence for a single letter character.

        Walks the four (script, case) buckets, prepends the
        corresponding ``letter_prefix.{script}_{case}`` cells when set
        in math_structures, and returns the result. ``None`` if the
        character isn't in any letter table.
        """
        for key, letters in self._letter_buckets():
            dots = letters.get(ch)
            if dots is None:
                continue
            prefix = self.math_structures.get(f"letter_prefix.{key}", ())
            return tuple(prefix) + (dots,)
        return None

    # -- Math function --------------------------------------------------

    def math_function(self, name: str) -> tuple[tuple[int, ...], ...] | None:
        """Look up a function-name abbreviation (sin / cos / log / ...).

        Returns ``None`` if the function isn't in the table — callers
        then fall back to spelling the name letter-by-letter via
        :meth:`letter`.
        """
        return self.math_functions.get(name)

    def math_function_max_name_len(self) -> int:
        """Longest key in the function table (``0`` when empty).

        The upper bound for the backend's greedy longest-match over a run of
        single-character ``<mi>`` elements — the shape MTEF and per-letter OMML
        produce. Without it the scan tries every remaining length at every
        start, which is cubic in the run and unbounded by the profile: a
        200-symbol expression of bare letters spent a quarter of a second
        proving that no prefix of it spells ``sin``. The table decides how far
        a match may reach, exactly as :meth:`phonetic_max_symbol_len` does for
        IPA.
        """
        return max((len(key) for key in self.math_functions), default=0)

    def math_function_big_op(self, name: str) -> bool:
        """Whether a function name acts as a "big operator" (its
        sub/superscripts go above/below rather than alongside).
        True for lim/max/min/sup/inf in cn_current.
        """
        return self.math_function_big_op_flags.get(name, False)

    def math_function_script_prefix(self, name: str) -> bool:
        """Whether a function takes a 46-dot prefix in front of its
        sub/superscript indicator. True for ``lim`` in cn_current."""
        return self.math_function_script_prefix_flags.get(name, False)

    # -- Math structures -----------------------------------------------

    def math_structure(self, name: str) -> tuple[tuple[int, ...], ...]:
        """Return the cell sequence for a named structural marker.

        Names use dotted form (``"fraction.bar"``, ``"script.sub"``,
        ``"sqrt.open"``, ``"letter_prefix.latin_lower"``, ...). Returns
        an empty tuple if the marker is absent — callers should treat
        that as "skip this marker" rather than crashing.
        """
        return self.math_structures.get(name, ())

    # -- Phonetic (English IPA) -----------------------------------------

    def phonetic_symbol(self, symbol: str) -> tuple[tuple[int, ...], ...] | None:
        """Cell sequence for one IPA phoneme (``"iː"`` / ``"tʃ"`` /
        ``"ə"``), or ``None`` when it isn't in the profile's phonetic
        table. The backend greedily matches the longest phoneme first, so
        a multi-character symbol resolves ahead of its single-character
        prefix (``tʃ`` before ``t``)."""
        return self.phonetic.get(symbol)

    def phonetic_max_symbol_len(self) -> int:
        """Longest IPA key length in the phonetic table (``0`` when
        empty). The phonetic backend uses this as the upper bound for its
        greedy longest-match scan, so the table — not a hardcoded 2 —
        decides how far each match may reach."""
        return max((len(key) for key in self.phonetic), default=0)

    # -- Music (BANA 2015 Music Braille Code) ---------------------------

    def music_cell(
        self, topic: str, entity: str
    ) -> tuple[tuple[int, ...], ...] | None:
        """Look up a BANA music cell sequence by topic + entity name.

        ``topic`` is one of the file names under ``resources/music/``
        (e.g. ``"notes"``, ``"octaves"``, ``"clefs"``); subdirectory
        topics are prefixed (``"instruments.keyboard"``,
        ``"vocal.music_lines"``).

        ``entity`` is the entry name inside the topic (e.g.
        ``"whole_or_16th_C"``, ``"g_clef_treble"``).

        Returns the cell sequence (one or more cells, each a dot tuple),
        or ``None`` if the topic/entity isn't loaded.
        """
        return self.music.get(topic, {}).get(entity)

    def music_topic(
        self, topic: str
    ) -> dict[str, tuple[tuple[int, ...], ...]]:
        """Return all entries in a topic, keyed by entity name. Empty
        dict if the topic isn't loaded — handy for iterating all
        entries of a kind (e.g. every note pitch / time value)."""
        return self.music.get(topic, {})

    def music_spec(self, topic: str, section: str) -> _Any:
        """Return a declarative rule section for a music topic, or ``None``.

        Unlike :meth:`music_cell` / :meth:`music_topic` (cell tables),
        spec sections carry rule-data the backend consumes directly — e.g.
        ``music_spec("chord_symbols", "kind_spec")`` returns the MusicXML
        ``<kind>`` -> emit-recipe map (a chord-kind keyed dict of
        ``[type, payload]`` pairs). Sourced from ``_``-prefixed sections
        in the topic JSON (see :func:`_load_music_specs`)."""
        return self.music_specs.get(topic, {}).get(section)

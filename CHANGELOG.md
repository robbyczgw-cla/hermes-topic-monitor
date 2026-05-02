# Changelog

All notable changes to this skill are documented here.

## Unreleased

### Added

- Added Signal Classes (`must_alert`, `digest_only`, `ignore`) to separate urgent alerts from digest material and noise.
- Added Source Trust Tiers for official/vendor/GitHub sources, reputable analysis, and low-trust social/forum/repost sources.
- Added required alert message shape: what changed, why it matters, recommended action, confidence, and dedupe note.
- Added fatigue-control guidance: per-domain cooldown, semantic cluster cooldown, score improvement gate, suppressed-items summary, and `data/feedback.jsonl`.
- Added Agent Chronicle feedback loop so only meaningful monitor events become diary/context threads.
- Added `references/web-search-plus-integration.md` with web-search-plus integration notes.

### Fixed

- Documented and retained the `search_web()` fallback fix: valid JSON with no extractable results no longer stops later search attempts from running.

### Privacy

- Changelog is written generically for public GitHub use. It intentionally contains no local chat IDs, private IPs, credentials, or installation-specific paths.

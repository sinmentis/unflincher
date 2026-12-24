# ADR 0002: One-off Perspective for an Entry Reflection

## Status

Accepted. Amends ADR 0001.

## Context

ADR 0001 made Perspective a single global setting. Hearing a second reading of one entry meant
changing that setting in Prompt Workshop, regenerating the entry, and changing it back. The entry
page now shows the reflection beside the entry, which makes asking for another reading there the
natural step.

## Decision

The entry page offers the active Perspective and the other shipped presets. Choosing one generates
that entry's reflection with it.

- The active Perspective does not change. Conversations, Life Reports, and other reflections keep
  using it, and the page says so.
- The choice is stored as an inactive version of the preset, with the active model. The reflection
  points to that version, so its heading always names the Perspective that wrote it. The same preset
  and model reuse one version.
- The preset's shipped text is used. Edits that were made to it in Prompt Workshop are Custom
  instructions and apply only while they are active.
- The new reflection replaces the one shown, as a regeneration already did.
- Retrying a failed reflection repeats the Perspective that failed.

## Consequences

- An archive can hold reflections from several Perspectives. Regenerating every entry from Prompt
  Workshop brings them back to the active one.
- Custom instructions still need Prompt Workshop.
- ADR 0001's rejection of a Perspective per Conversation stands.

# Performance prompt banks

A performance can have several good realizations. A prompt bank lets the existing performance path select among reviewed directions without giving every recurring reaction the same sound. Banks are scoped to the intended state, the exact voice conditioning and the backend. Agony, pleasure and alarm use separate banks. A method that works for one character does not automatically qualify another character.

The selector uses the saved seed, source occurrence and bank identity. It avoids the preceding variant from the same bank when another active variant is available. It records the chosen prompt, native seed, approval and bank revision in the plan and synthesis identity. Resuming a bound job keeps that choice; it does not roll again. Previously saved takes retain their recorded selections.

This is selection within the existing performance binding and request path, not another model stage. Source interpretation still determines the actor, vocal action and intended state. Compatible invented acting circumstances are welcome when they capture the character. Banks do not provide evidence for assigning dialogue.

## Configure a bank

`document.performance.prompt_banks` is a list. Each bank has:

| Field | Meaning |
| --- | --- |
| `id`, `revision` | Stable name and revision of the reviewed method set. |
| `intent` | One intended performance, such as `sustained_agony`. |
| `mode` | `speech` for source words or `vocal` for a separate vocal action. |
| `event_kind` | Required for a vocal bank; matches the captured action, such as `scream`. |
| `backend_sha256` | Hash of the original reviewed backend identity, retained as review provenance. |
| `backend_recipe_sha256` | Optional verified recipe scope for the pinned Linux CUDA adapter; permits installation-path and known setup-annotation changes. |
| `reference_identity` | Hash of `full_cast.voice_identity(voice)`, including reference audio and its transcript. |
| `variants` | Acting directions with unique IDs and recorded review approvals. |

Every variant has `id`, `instruction` and `approval`. Optional `cfg_scale` defaults to1. A vocal variant also has `synthesis`, containing the reviewed synthetic sound. A spoken variant cannot replace the source words. An inactive variant stays in history with `active:false`, while new bindings choose from the remaining active variants.

When a method is only qualified at a particular native seed, set its optional `seed` to that reviewed integer (0 through 4294967295). Occurrence seeds still vary the choice among methods; synthesis starts with the chosen method's reviewed seed. Without this field, the existing occurrence-derived native seed remains in use. Resuming preserves the saved choice and seed. An explicit retake can request another seed; its request identity records that the reviewed seed was not retained. That new output needs its own listening verdict.

Select the bank's `intent` with `prompt_bank` on an existing reviewed `vocal_reactions` entry or `passage_instructions` entry. The action retains its source span, actor, context and witnesses. A vocal reaction uses a bank for the same event kind; a groan is not silently substituted for a source scream. Spoken banks use one plain direction request with the original words. They do not combine with frame schedules, narration conditioning or separate tuning overrides.

An explicitly requested bank must match the voice, backend, mode and intended state. Otherwise binding reports that no reviewed bank matches. It does not borrow another character's method. New synthetic candidates remain opt-in and unqualified; selecting a reviewed bank is separate from previewing an unqualified candidate.

Without `backend_recipe_sha256`, the original exact backend hash remains required. To make a reviewed bank portable between installations of the same pinned Linux CUDA recipe, obtain this optional value from `prompt_banks.backend_recipe_sha256(reviewed_backend)`. The helper identifies the model, runtime revision, Python binary, inference source, worker, environment fingerprint and execution settings. Normal backend admission still verifies the installed assets. Unknown execution options, changed fingerprints, other platforms or other recipes cannot use this portable scope. Each effective voice/state/mode scope must have only one active bank; an overlapping legacy bank must be replaced rather than left alongside its portable equivalent.

Portable selections retain the original review backend hash and record `backend_scope:verified_recipe` with the recipe hash. Actual generation keeps its own backend and PCM receipt. Existing audio keys are not normalized or relabelled, and legacy bank selections remain unchanged. This is reuse of the same reviewed execution recipe, not an acoustic qualification for another voice or performance.

## Review and qualification

Assess each different intended state independently. A single winner is useful when several methods aim for the same performance; it cannot represent whether agony, pleasure and alarm each succeed. Keep the actual listener's verdicts beside the exact request and reference. A matching transcript establishes words, not convincing acting.

The initial local comparisons demonstrate the need for this scope: three identical-vowel directions conveyed their intended states with one accepted voice, while all three failed with another. Both voices had a convincing longer agony cry, and an abbreviated agony direction could sound like pleasure. These observations do not qualify every character or every seed.

Further seed comparisons kept one character, instruction and vocal input fixed, yet produced injury, fear and sobbing at different seeds. Keep the exact reviewed instruction, guidance and seed together when that is the extent of the evidence. Neither a saved seed nor a convincing original sentence guarantees delivery on different words or in a joined scene. Review each generated take against its intended state; a combined sequence needs individual verdicts when only some clips succeed.

The routing contract has software tests for stable selection, variation, resuming, withdrawn variants, unchanged speech and actor/backend/state separation. Native listening remains the quality check for the bank's methods and their transfer to a book.

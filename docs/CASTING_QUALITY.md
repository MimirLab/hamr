# Casting quality target

Automatic casting should synthesize a recognizable character and an iconic voice. The target is fidelity to the character's concept, not a source-cited biography. Invented traits, motivations, background details and metaphors are acceptable when they make that concept more coherent and playable. Fabrication by itself is not a casting defect.

Use all available cues: source dialogue and behavior, whole-book and series context, names, cultural signals, physical and fantastic form, and the listener's reviews. Establish the defining temperament and archetypal pattern, then build a rich synthetic persona around it. A playful trickster should become more vivid through that synthesis. Technical expertise should not automatically turn the trickster into a solemn scholar.

Evaluate portraits and voices for whether they preserve the defining character, whether their imaginative choices support one coherent persona, and whether the performance conveys it. Compare repeated generations and held-out characters, including sparse roles and fantastic beings. Review feedback is evidence for improving the general engine. A verifier's factual approval and a single successful audition are insufficient quality measures; complete-book listening is part of the loop.

Source attribution and creative casting have different outputs. Keep literal source text and identity evidence available for deciding who speaks. Use the synthetic persona to direct an actor and the speech engine. Preserve that distinction in data contracts so creative additions can enrich casting without becoming alleged source evidence in later dialogue identification.

This is a development requirement. Current prompts and evaluators that reject creative material merely for being invented need to be brought into line with it. Qualify the resulting character and voice behavior before claiming automatic casting meets the target.

The development actor-preparation API supports `cast_actor.complete(..., creative_casting=True)`. It saves a concept, an expanded synthetic persona and a separate conceptual-fidelity review, then carries the approved creative interpretation into acoustic design and phrasing. The native inspector exposes that artifact as `creative_casting`. Literal dossier claims remain separate. Each stage resumes independently; changed source or prompts start a new generation while retaining the earlier one. Explicitly selected actors stay pinned. A proposal judged to drift remains pending review.

The conceptual review names supplied character anchors that the proposed persona contradicts. Enduring character observations, reviewed direction and explicit actor constraints can justify a hold. Names and setting alone leave personality open to invention; a name-only portrait receives a coherence check without an invented expected temperament. Age, presentation, embodiment and other explicit actor constraints still apply when biography material is sparse. Temporary or hypothetical traits remain creative context rather than permanent personality requirements.

Creative inputs preserve the categories attached to character material and combine repeated statement rows, retaining their scopes and stances. Short original context accompanies capabilities so a specialized term can keep its meaning in the story world. The writer produces a character portrait; the existing acoustic and phrasing stages turn that interpretation into supported voice instructions. Keep the generated portrait and the compiled voice specification visible together during review.

Creative-stage development also checks output completeness: a character name by itself or a paragraph cut off mid-sentence is not a usable actor portrait. Keep these failures pending without discarding completed earlier stages. This is a formatting requirement, independent of whether the portrait invents details. A model's own fidelity approval does not establish that a cast is ready for the listener; qualify recognizable character, transfer across roles and actual Breeze performances before bulk publication.

This stage is opt-in during qualification. Its flag is saved in the actor ledger as `creative_casting_revision: 1`; old jobs keep their existing recipe. Conceptual fit, transfer to the intended local models and actual speech still require evaluation before broader activation.


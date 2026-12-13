// An illustrative casting exercise. Only the central excerpt has recordings.
// Both packaged readings use the same single narrator. Never import a role
// or a portrait from this exercise into the user's jobs.
const chapter = 'Chapter 3 · The crossing';
const roles = [
  ['narrator', 'Narrator', 'Storyteller',
    'An old friend by the hearth who knows every bend in the river. With one small pause, a familiar path becomes a very dangerous place.',
    'A warm, steady storyteller with a twinkle in the quiet moments.',
    'Leave a little silence before the latch begins to turn.'],
  ['mara', 'Mara Vale', 'Ferryman’s daughter',
    'Mara meets danger with a joke. Her courage arrives a heartbeat before she believes in it.',
    'Warm, dry wit with a light northern accent. A smile just behind the words.',
    'Start in a whisper to keep Ivo calm. Let the last warning break into a shout.'],
  ['ivo', 'Ivo Reed', 'Mapmaker',
    'An apprentice who can draw the whole river from memory and still gets lost on his way home. Ivo asks questions when he’s afraid.',
    'Curious, precise and clear. He gives each unfamiliar name a little extra time.',
    'Keep the question low, as though the river might answer.'],
  ['ferry', 'The Ferryman', 'Keeper of the ford',
    'He knows the price of a crossing, even when the passenger has no coin. The tide has taught him to wait for an answer.',
    'A salt-roughened voice, economical with words and generous with silence.',
    'Give the warning as gently as a father tucking a child into bed.']
].map(([id, name, part, portrait, direction, suggestion]) => ({id, name, part, portrait, direction, suggestion}));
const script = [
  ['ferry', '“Whatever you hear, don’t look back,” said the ferryman.', 'Quiet warning'],
  ['ivo', '“What if it calls my name?” Ivo asked.', 'Uneasy'],
  ['mara', '“Keep your eyes on the lantern,” she whispered, “until the footsteps fade.”', 'Whisper'],
  ['narrator', 'The latch began to turn.', 'Measured'],
  ['mara', '“Run for the bridge!” she shouted.', 'Shout']
];
export const sample = {
  id: 'sample', title: 'The Lantern at the Ford', narrator: 'Nigel Thornberry', chapters: [chapter],
  roles, blocks: script.map(([,source], i) => ({id: String(i), chapter, source})),
  lines: script.map(([role,text,delivery], i) => ({role, text, delivery, chapter, blocks:[String(i)]}))
};
export const readings = ['Expressive', 'Plain'].map(style => ({
  // Phrase starts in the two bundled recordings, in seconds.
  cues: style==='Expressive' ? [0,5.58,8.20] : [0,4.80,6.82],
  src: 'lantern-' + style.toLowerCase() + '.mp3', title: chapter, subtitle: style + ' · ' + sample.narrator
}));

# On the name and the artwork

## The shape a story takes

In Cleasby and Vigfusson's *An Icelandic-English Dictionary*, **hamr** covers skin and shape, including mythical changes of form. The entry connects it with *skipta hömum*, changing shape. In chapter 7 of *Ynglinga saga*, Odin takes other forms while his body rests.

hamr borrows that image for an audiobook engine. The interpretation behind the page is a story keeping its identity while taking on a new audible presence. The raven, book and flowing ink make that transformation visible. The headphones are our addition to the folklore.

- [Cleasby–Vigfusson, p. 236, hamr](https://www.germanic-lexicon-project.org/html/oi_cleasbyvigfusson/b0236.html)
- [Ynglinga saga, chapter 7, Samuel Laing's translation](https://sacred-texts.com/book/heimskringla-or-the-chronicle-of-the-kings-of-norway/the-ynglinga-saga)

## Original project illustrations

These images were made for hamr using OpenAI's built-in image-generation tool. They combine a woodblock-print treatment, Nordic storybook ornament and a listening raven. They do not depict the performers in the cast.

| File | Use |
| --- | --- |
| [hamr-storyforge.png](art/hamr-storyforge.png) | Wide, opaque storybook illustration at the top of the README. |
| [hamr-listener.png](art/hamr-listener.png) | Transparent raven vignette at the end of the page. |

The documentation and Studio share these illustrations. The wheel includes both images, the sample cast, the two lantern readings, voice previews and references. Studio also ships local Latin subsets of Source Serif 4 and Source Sans 3 from Fontsource with their SIL Open Font License files.

## Generation prompts

### Storybook header

Use case: illustration-story. Asset type: original wide hero illustration for the GitHub page of hamr, an audiobook engine named after the Old Norse word for skin, form, and the shape a being takes. Primary request: a delightful, soulful Norse storybook illustration about written stories changing into living voices. Scene: an open, beautifully worn storybook in a cozy midnight scriptorium, a small brass recording microphone beside it. Golden ink rises from the pages as a flowing ribbon, becoming a raven in flight and a wolf's profile before dissolving into gentle sound waves. A second small raven wearing oversized listening headphones perches on the book's edge, alert and slightly mischievous, as though supervising the transformation. The images emerging from the book must feel like one continuous act of shapeshifting, not separate clip art. Style: richly textured hand-cut woodblock print mixed with illuminated Nordic folk-tale illustration, confident elegant shapes, tactile paper grain, intricate but restrained interlaced border, warm human charm, an actual picture worth looking at. Composition: panoramic landscape roughly 2.5:1, clear readable silhouettes at GitHub README width, one cohesive scene with generous visual breathing room. Mood: wonder, a warm light in a cold night, quietly humorous. Colors: midnight blue, weathered parchment, warm copper-gold, muted northern teal. Constraints: no text or lettering, no watermark, no real people or existing fictional characters, no horned helmets, no fake runic inscriptions, no corporate stock-art style, no glossy 3D, no photorealism. Opaque finished background.

### The listener

Use case: illustration-story. Asset type: original small mascot illustration for the GitHub README of hamr, a local audiobook project inspired by Old Norse shapeshifting. Primary request: a wonderfully characterful raven listener, sitting on a closed well-loved book and wearing slightly oversized comfortable headphones. It tilts its head with the pleased, conspiratorial expression of a bird that has just heard a very good story. One feather lifts as a subtle sound-wave flourish. Keep its posture birdlike rather than humanoid. Style: hand-cut woodblock print blended with Nordic folk-tale book illustration, tactile confident feather shapes, warm and witty, handmade imperfect ink edges, finely chosen details that read beautifully small. Palette: deep midnight blue feathers, copper-gold headphones and book details, parchment and muted teal accents. Composition: one centered complete raven and book with comfortable margins, attractive compact silhouette, designed to display at 200 to 250 pixels wide. Constraints: genuinely transparent background, no lettering or words, no background scene, no watermark, no real person or known fictional character, no fake runes, no glossy 3D or corporate clip art.

### Studio sample cast

The built-in OpenAI image generator made [the Studio portrait sheet](../src/audiobook/studio/portraits.png) with this prompt.

Use case: illustration-story. A square, precisely divided 2 by 2 sprite sheet of four beautifully hand-engraved character portraits, for a Norse folk tale audiobook called The Lantern at the Ford. Exactly four full-bleed equal square tiles, edge to edge with no gutters, no letters, no text, no border or decoration. Each tile has a close-up bust centered exactly within its own quadrant, clear silhouettes, expressive faces large enough for tiny circular avatar crops. Luminous gold on deep teal and dark navy woodcut outlines, copper, faded sage, warm ivory, subtle parchment grain, antique storybook etching with vivid flat gouache colors and bold fine hatching. Top left: the narrator, a knowing black raven in profile, with a large gold moon behind its head, deep midnight blue background. Top right: Mara, a playful, clever young adult ferryman's daughter with freckles, flowing auburn braided hair, green hooded cloak, a mischievous smile, windblown wisps, turquoise background. Bottom left: Ivo, a thoughtful young adult male traveler with dark brown skin, black curls, a russet scarf and navy coat, warm ochre sky behind. Bottom right: the ferryman, a burly older man with weathered features, silver beard, blue woolen watch cap, rough coat, dark sea green background. Keep these four portraits exactly the same size with eyes and faces centered in each square, no elements crossing the midlines.

### Studio bindings and scene illustration

The [bookplate sheet](../src/audiobook/studio/bookplates.png) contains four original woodcuts generated for Studio. A lantern on the river illustrates the sample. The stag, sailing boat and castle decorate Studio bindings for books without a displayable cover. Studio draws the title as text over the binding. These illustrations never replace artwork in an exported audiobook.

The image brief called for a two-by-two square sheet of edge-to-edge Nordic storybook prints with fine engraved lines, a different ink color for each scene and gold-leaf highlights. The four scenes depict a lantern on a moonlit jetty, a white stag in an emerald forest, a sailboat on a vermilion sea and a castle under a crescent moon.

### Studio night sky

OpenAI’s built-in image generator made the [lakeside village](../src/audiobook/studio/starlit-village.png) for the Studio banner. The brief called for a panoramic gouache illustration in the style of a Nordic storybook from the early 1900s, with timber cottages and amber reflections on the water. A second pass used the village as a reference for the level of detail across both shores. Moonlight picks out snow on the ridges, a waterfall in the pines and a little boat with a lantern. Studio extends the painted sky above the valley and keeps the window light warmer than the slopes and lake. The stars stay put as the figures change. Each new outline connects points in the same scattered field. Studio traces the ridges and steeple to keep stars off the slopes. An SVG mask reveals the original painted windows, lanterns and reflections through the night shading. When replacing the painting, update the skyline in [story-motion.js](../src/audiobook/studio/story-motion.js) and check the phone crop.

OpenAI’s built-in image generator also painted three variations on the original lake. The [fantasy castle](../src/audiobook/studio/starlit-fantasy.png) has a striped longship, the [mystery town](../src/audiobook/studio/starlit-mystery.png) a steam ferry and the [astronomers’ outpost](../src/audiobook/studio/starlit-observatory.png) a glass-canopied launch. Each brief kept the same framing, pier, rocks and waterline. Studio blends only the waterfront and boat into the original view. [shore.js](../src/audiobook/studio/shore.js) places the lights in painting coordinates and adds evergreen boughs and ripples. The silver reflection follows the moon as the heading changes width.

The chimney wisps and ferry steam start at the painted flues. Soft masks mute the original smoke underneath. Thin highlights follow the contours of the waterfall and collect in the foam below. The bat, owl and jumping fish appear one at a time. The small owl glides between the pines and the jetty. The bat hunts in a narrower band along the trees. Two fireflies drift among the pines and pulse at different intervals. Once in a long while the neck and back of a lake serpent break the surface beyond the waterfall. In the recording scene, a lantern keeper walks out to the last mooring post and pauses over the water. The pier boards sit at y = 405 in all four paintings, so the keeper and the reflection stay in place as the shore changes. Animation preview shortens the quiet intervals so the details are easier to see.

Shooting stars travel in the same clipped sky as the constellations, behind the moon. Two wisps of cloud cross at different speeds. The nearer one catches the light of the gold figures as they pass. The sky and shore pause together when the banner is out of view.

Each round shuffles twelve figures. The raven, wolf and stag share the sky with the serpent, hare, whale, owl, horse, salmon, boar, swan and fox. Each gold spirit and its trail follow the same curve. The hare bounds, the raven alternates wingbeats with glides, the wolf lifts its muzzle for one howl and the whale exhales at the crest of a long arc. The owl flies in profile and turns with the direction of travel. The [nine additional drawings](../src/audiobook/studio/spirits.js) are original SVG paths. Jonas Lau Markussen’s *The Anatomy of Viking Art* (2018) informed the use of spirals at the joints, ribbon bodies and curled feather tips. The constellations leave gaps in each silhouette for the viewer to fill in.
